// Used by the four feature pages: the video, the drawing on top of it, and the settings form.
//
// Each feature has a list of zones. A zone has a name and its own line or area.
//
// Each page calls startFeature() with:
//   name           the feature, as the server knows it
//   load()         get the results and fill in the numbers
//   draw()         draw on top of the video, for the current frame
//   points(zone)   the zone's line or area
//   closed         true for an area, false for a line
//   newZone(name)  a new zone with that name and no points yet

const BLUE = "#4cc3ff";
const GREEN = "#35d6a4";
const AMBER = "#ffb020";

const video = find("video"); // the heatmap page has a picture instead
const canvas = find("overlay");
const pen = canvas.getContext("2d");
const form = find("settings");

let info;            // the chosen video
let frames = [];     // the people in every frame
let fps = 25;
let frame = 0;       // the frame on screen now
let first = 0;       // a live camera drops old frames; this is the number of frames[0]
let settings;        // this feature's settings, with its list of zones
let zoneIndex = 0;   // the zone being changed in Settings
let editing = false;
let selected = null;   // the point the user last clicked
let newPoints = null;  // the points of a new line or area while the user draws it

// ---------- Drawing ----------

// Sizes are chosen for a 1920 wide video and shrink for smaller ones.
const size = pixels => pixels * Math.max(canvas.width, canvas.height) / 1920;

function drawBox(person, colour, label) {
  const [left, top, right, bottom] = person.box;
  pen.strokeStyle = colour;
  pen.lineWidth = size(3);
  pen.strokeRect(left, top, right - left, bottom - top);
  if (!label) return;

  pen.font = `600 ${size(28)}px Plex`;
  pen.lineWidth = size(6);
  pen.strokeStyle = "black";
  pen.fillStyle = colour;
  pen.strokeText(label, left, top - size(10));
  pen.fillText(label, left, top - size(10));
}

function drawName(name, [x, y], colour) {
  pen.font = `600 ${size(26)}px Plex`;
  pen.lineWidth = size(6);
  pen.strokeStyle = "black";
  pen.fillStyle = colour;
  pen.strokeText(name, x + size(10), y + size(32));
  pen.fillText(name, x + size(10), y + size(32));
}

// The points to draw for a zone. The zone being drawn shows its new points.
const pointsOf = (zone, i) => i === zoneIndex && newPoints ? newPoints : page.points(zone);

// The zone being changed in Settings is drawn thicker than the others.
const lineWidthOf = i => size(editing && i === zoneIndex ? 7 : 4);

function drawAreas() {
  settings.zones.forEach((zone, i) => {
    const points = pointsOf(zone, i);
    const colour = zone.leave_out ? AMBER : BLUE;
    pen.beginPath();
    for (const [x, y] of points) pen.lineTo(x, y);
    if (points !== newPoints) pen.closePath();
    pen.strokeStyle = colour;
    pen.lineWidth = lineWidthOf(i);
    pen.setLineDash(zone.leave_out ? [size(16), size(10)] : []);
    pen.stroke();
    pen.setLineDash([]);
    if (points.length) drawName(zone.leave_out ? `${zone.name} (left out)` : zone.name, points[0], colour);
  });
}

// One zone in the results on the right: its name and a big number for each label.
// Returns the list item and the number elements, so the page can change the numbers.
function zoneItem(name, labels) {
  const item = make("li");
  const row = make("div");
  row.className = "numbers";
  const numbers = labels.map(label => {
    const number = make("strong", "0");
    const box = make("p");
    box.append(number, make("span", label));
    row.append(box);
    return number;
  });
  item.append(make("h2", name), row);
  return { item, numbers };
}

function drawHandles() {
  for (const point of shape()) {
    pen.beginPath();
    pen.arc(point[0], point[1], size(14), 0, 2 * Math.PI);
    pen.fillStyle = point === selected ? BLUE : "white";
    pen.fill();
    pen.strokeStyle = "black";
    pen.lineWidth = size(5);
    pen.stroke();
  }
}

function redraw() {
  pen.clearRect(0, 0, canvas.width, canvas.height);
  page.draw();
  if (editing) drawHandles();
}

// ---------- Video ----------

// The browser calls this for every new picture, so the boxes stay in step with the video.
function onNewPicture(now, picture) {
  frame = Math.min(Math.round(picture.mediaTime * fps), frames.length - 1);
  redraw();
  video.requestVideoFrameCallback(onNewPicture);
}

// Start a video. If the browser won't start it on its own, it starts on the first click or key press.
function autoplay(clip) {
  clip.play().catch(error => {
    if (error.name !== "NotAllowedError") return; // stopped by a pause, which is fine
    const start = event => {
      if (!editing && !event.target.closest("#pause")) clip.play().catch(() => {});
    };
    addEventListener("pointerdown", start, { once: true });
    addEventListener("keydown", start, { once: true });
  });
}

const play = () => autoplay(video);

// Starts as soon as the camera is chosen, so the video plays while the numbers load.
function startVideo() {
  video.src = `/video/${info.id}.mp4`;
  play();
}

// Once the people have loaded: the Pause button, and the boxes in step with the video.
function setUpVideo() {
  const pause = find("pause");
  const toggle = () => video.paused ? play() : video.pause();
  pause.addEventListener("click", toggle);
  pause.textContent = video.paused ? "Play" : "Pause";
  video.addEventListener("play", () => pause.textContent = "Pause");
  video.addEventListener("pause", () => pause.textContent = "Play");
  video.requestVideoFrameCallback(onNewPicture);
}

// ---------- Live camera ----------

// A live camera has no video file. The page keeps asking for the newest picture,
// then the people and numbers for that same picture, and shows them together.

const LIVE_HEATMAP_SECONDS = 10; // the heatmap is slow to paint, so it changes less often
let livePaused = false;

const wait = seconds => new Promise(done => setTimeout(done, seconds * 1000));

// The address of this page's numbers. A live page says which frames, so they match its picture.
function resultsAddress() {
  const address = `/api/videos/${info.id}/${page.name}`;
  return info.live ? `${address}?start=${first}&upto=${first + frames.length - 1}` : address;
}

function loadPicture(picture, address) {
  return new Promise((done, failed) => {
    picture.onload = done;
    picture.onerror = () => failed(new Error("The newest picture could not be loaded."));
    picture.src = address;
  });
}

async function showNewest(still) {
  const latest = await api(`/api/videos/${info.id}/people`);
  const newest = latest.first + latest.frames.length - 1;
  await loadPicture(still, `/api/videos/${info.id}/picture.jpg?number=${newest}`);
  ({ fps, frames, first } = latest);
  await page.load();
  frame = frames.length - 1;
  if (!newPoints) find("note").textContent = latest.problem || info.note;
  redraw();
}

function setUpLive() {
  for (const help of document.querySelectorAll(".jump-help")) help.hidden = true;

  const pause = find("pause");
  pause?.addEventListener("click", () => {
    livePaused = !livePaused;
    pause.textContent = livePaused ? "Play" : "Pause";
  });

  // The video pages swap their video for a picture. The heatmap page already has a picture.
  let still = null;
  if (video) {
    still = make("img");
    still.alt = "The newest picture from the camera";
    video.replaceWith(still);
  }

  async function keepUpdating() {
    while (!resting) { // stops for good once this page is hidden behind the full-screen copy
      if (!livePaused && !editing) {
        try {
          if (still) await showNewest(still);
          else await page.load();
        } catch (error) {
          find("note").textContent = error.message;
        }
      }
      await wait(still ? 0.3 : LIVE_HEATMAP_SECONDS);
    }
  }
  keepUpdating();
}

// Click a chart to jump there. "left" and "right" are the ends of the chart, out of 360.
function jumpOnClick(chart, left, right) {
  chart.addEventListener("click", event => {
    if (info.live) return; // a live camera only has "now"
    const box = chart.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width * 360;
    const part = Math.min(Math.max((x - left) / (right - left), 0), 1);
    video.currentTime = part * (frames.length - 1) / fps;
  });
}

// ---------- Settings ----------

const zone = () => settings.zones[zoneIndex];

// Fields marked data-zone belong to the chosen zone. The others are for every zone.
const ownerOf = field => "zone" in field.dataset ? zone() : settings;

function fillForm() {
  for (const field of form.querySelectorAll("[name]")) {
    if (field.type === "checkbox") field.checked = Boolean(ownerOf(field)[field.name]);
    else field.value = ownerOf(field)[field.name];
  }
  fillZonePicker();
}

function readForm() {
  for (const field of form.querySelectorAll("[name]")) {
    const owner = ownerOf(field);
    if (field.type === "checkbox") owner[field.name] = field.checked;
    else if (field.type === "number" || field.type === "range") owner[field.name] = Number(field.value);
    else owner[field.name] = field.value.trim();
  }
}

function fillZonePicker() {
  const picker = find("zone-picker");
  picker.replaceChildren(...settings.zones.map((zone, i) => new Option(zone.name || "(no name)", i)));
  picker.value = zoneIndex;
  find("remove-zone").disabled = settings.zones.length === 1;
}

function chooseZone(i) {
  readForm(); // keep what was typed for the zone we are leaving
  stopDrawing();
  zoneIndex = i;
  fillForm();
  redraw();
}

// "Zone 2", or the next number that isn't taken
function newZoneName() {
  const taken = settings.zones.map(zone => zone.name);
  let number = settings.zones.length + 1;
  while (taken.includes(`Zone ${number}`)) number++;
  return `Zone ${number}`;
}

function setUpZones() {
  find("zone-picker").addEventListener("change", event => chooseZone(Number(event.target.value)));

  find("add-zone").addEventListener("click", () => {
    readForm();
    settings.zones.push(page.newZone(newZoneName()));
    chooseZone(settings.zones.length - 1);
    startOrFinishDrawing(); // a new zone is empty, so the user draws it
    form.querySelector("[name=name]").select(); // ready to type the zone's name
  });

  find("remove-zone").addEventListener("click", () => {
    if (!confirm(`Remove the zone "${zone().name}"? It goes when you click Save.`)) return;
    settings.zones.splice(zoneIndex, 1);
    zoneIndex = 0;
    stopDrawing();
    fillForm();
    redraw();
  });
}

function showForm(open) {
  editing = open;
  stopDrawing();
  find("results").hidden = open;
  form.hidden = !open;
  find("settings-error").textContent = "";
  canvas.classList.toggle("editing", open);
  if (video && !info.live) open ? video.pause() : play(); // a live page stops updating while editing
  redraw();
}

function setUpForm() {
  let before; // a copy, in case the user cancels

  document.querySelector(".open-settings").addEventListener("click", () => {
    before = structuredClone(settings);
    fillForm();
    showForm(true);
  });

  find("cancel").addEventListener("click", () => {
    settings = before;
    zoneIndex = Math.min(zoneIndex, settings.zones.length - 1);
    showForm(false);
  });

  form.addEventListener("change", () => {
    readForm();
    fillZonePicker(); // the zone's name may have changed
    redraw();
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (newPoints && !finishDrawing()) return;
    readForm();
    const notDrawn = settings.zones.findIndex(zone => page.points(zone).length < fewestPoints());
    if (notDrawn !== -1) {
      chooseZone(notDrawn);
      startOrFinishDrawing();
      find("settings-error").textContent = `Draw "${zone().name}" on the picture before saving.`;
      return;
    }
    try {
      await api(`/api/videos/${info.id}/settings/${page.name}`, "PUT", settings);
      await page.load();
      showForm(false);
    } catch (error) {
      find("settings-error").textContent = error.message;
    }
  });
}

// ---------- Changing the chosen zone's line or area ----------

const shape = () => newPoints || page.points(zone());
const shapeName = () => page.closed ? "area" : "line";
const fewestPoints = () => page.closed ? 3 : 2;

function showShapeTools() {
  const drawHelp = "Click on the picture to place each point. Double-click the last one to finish.";
  const changeHelp = `Drag a point to move it. Click on the ${page.closed ? "edge" : "line"} to add a point. Then click Save.`;

  find("shape-help").textContent = newPoints ? drawHelp : changeHelp;
  find("draw-new").textContent = newPoints ? "Finish drawing" : page.points(zone()).length ? "Draw this zone again" : "Draw this zone";
  find("remove-point").disabled = !selected || shape().length <= fewestPoints();

  // The bar under the video
  find("note").textContent = newPoints ? drawHelp : info.note;
  find("quick-draw").textContent = newPoints ? "Finish drawing" : `Draw ${shapeName()}`;
}

function stopDrawing() {
  newPoints = null;
  selected = null;
  showShapeTools();
}

// Swap the old points for the new ones. Returns false if there are too few.
function finishDrawing() {
  if (newPoints.length < fewestPoints()) {
    find("settings-error").textContent = `Place at least ${fewestPoints()} points to make the ${shapeName()}.`;
    return false;
  }
  const points = page.points(zone());
  points.splice(0, points.length, ...newPoints);
  find("settings-error").textContent = "";
  stopDrawing();
  return true;
}

function startOrFinishDrawing() {
  if (newPoints) {
    finishDrawing();
  } else {
    if (!editing) document.querySelector(".open-settings").click();
    newPoints = [];
    selected = null;
  }
  showShapeTools();
  redraw();
}

function pointUnderMouse(event) {
  const box = canvas.getBoundingClientRect();
  const x = (event.clientX - box.left) / box.width * canvas.width;
  const y = (event.clientY - box.top) / box.height * canvas.height;
  return [Math.round(Math.min(Math.max(x, 0), canvas.width)), Math.round(Math.min(Math.max(y, 0), canvas.height))];
}

function distanceToEdge([x, y], [x1, y1], [x2, y2]) {
  const width = x2 - x1;
  const height = y2 - y1;
  const along = ((x - x1) * width + (y - y1) * height) / (width ** 2 + height ** 2 || 1);
  const part = Math.min(Math.max(along, 0), 1);
  return Math.hypot(x - x1 - part * width, y - y1 - part * height);
}

// If the mouse is on the line between two points, put a new point there.
function addPointOnEdge(mouse) {
  const points = shape();
  const edges = page.closed ? points.length : points.length - 1;
  for (let i = 0; i < edges; i++) {
    const next = points[(i + 1) % points.length];
    if (distanceToEdge(mouse, points[i], next) < size(20)) {
      points.splice(i + 1, 0, mouse);
      return mouse;
    }
  }
  return null;
}

function setUpShapeTools() {
  let held = null;
  showShapeTools();

  canvas.addEventListener("pointerdown", event => {
    if (!editing) return;
    const mouse = pointUnderMouse(event);
    const clicked = shape().find(([x, y]) => Math.hypot(x - mouse[0], y - mouse[1]) < size(30));

    if (newPoints) {
      // The second click of a double-click lands on the point just placed
      if (clicked) finishDrawing();
      else newPoints.push(mouse);
    } else {
      held = selected = clicked || addPointOnEdge(mouse);
      if (held) canvas.setPointerCapture(event.pointerId);
    }
    showShapeTools();
    redraw();
  });
  canvas.addEventListener("pointermove", event => {
    if (!held) return;
    [held[0], held[1]] = pointUnderMouse(event);
    redraw();
  });
  canvas.addEventListener("pointerup", () => held = null);
  canvas.addEventListener("pointercancel", () => held = null);

  find("draw-new").addEventListener("click", startOrFinishDrawing);
  find("quick-draw").addEventListener("click", startOrFinishDrawing);

  find("remove-point").addEventListener("click", () => {
    const points = shape();
    points.splice(points.indexOf(selected), 1);
    selected = null;
    showShapeTools();
    redraw();
  });
}

// ---------- Start ----------

let page;

function showMessage(text) {
  const message = make("p", `${text} `);
  message.className = "empty";
  const link = make("a", "Go to Cameras");
  link.href = "cameras.html";
  message.append(link);
  document.querySelector("main").replaceChildren(message);
}

function setUpPicker(videos) {
  const picker = find("picker");
  picker.append(...cameraOptions(videos, info.id)); // grouped by North, South, East and West
  picker.addEventListener("change", () => location.search = `?video=${picker.value}`);
}

async function startFeature(featurePage) {
  page = featurePage;
  try {
    const all = await api("/api/videos");
    const videos = all.filter(choice => choice.ready && choice.features.includes(page.name));
    if (videos.length === 0) {
      showMessage("No camera is set up for this page yet.");
      return;
    }

    const wanted = new URLSearchParams(location.search).get("video");
    info = videos.find(choice => choice.id === wanted) || videos[0];
    settings = info[page.name];
    canvas.width = info.width;
    canvas.height = info.height;
    document.querySelector(".stage").style.setProperty("--shape", info.width / info.height);

    if (video && !info.live) startVideo();
    if (video) {
      ({ fps, frames, first } = await api(`/api/videos/${info.id}/people`));
      frame = info.live ? frames.length - 1 : 0;
    }
    await page.load();
    setUpPicker(videos);
    setUpForm();
    setUpZones();
    setUpShapeTools();
    if (info.live) setUpLive();
    else if (video) setUpVideo();
    redraw();
  } catch (error) {
    showMessage(error.message);
  }
}

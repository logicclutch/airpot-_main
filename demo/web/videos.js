// The Cameras page: the list of cameras and the form to add one.
// A camera is either a video file or a live RTSP camera. The code calls them all videos.

const form = find("add");

function featureTicks(chosen) {
  return PAGES.map(page => {
    const label = make("label");
    label.className = "tick";
    const tick = make("input");
    tick.type = "checkbox";
    tick.value = page.id;
    tick.defaultChecked = chosen.includes(page.id); // "default" so that form.reset() keeps it
    label.append(tick, page.name);
    return label;
  });
}

const ticked = box => [...box.querySelectorAll("input:checked")].map(tick => tick.value);

// No zone, North, South, East, West
const sideOptions = chosen => [new Option("No zone", ""), ...SIDES.map(side => new Option(side, side, false, side === chosen))];

// ---------- The list ----------

function progressText({ text, done, total }) {
  return done ? `${text}: ${Math.round(done / total * 100)}%` : text;
}

let renaming = false; // the list is left alone while a new name is being typed

// Puts a box to type the new name in where the camera's name was
function startRename(info, title) {
  const form = make("form");
  form.className = "rename";
  const input = make("input");
  input.value = info.title;
  input.required = true;
  input.maxLength = 60;
  input.setAttribute("aria-label", "Camera name");
  const save = make("button", "Save");
  save.className = "main-button";
  const cancel = make("button", "Cancel");
  cancel.type = "button";
  form.append(input, save, cancel);

  const item = title.closest("li");
  cancel.addEventListener("click", () => {
    renaming = false;
    form.replaceWith(title);
    item.classList.remove("renaming");
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    run(async () => {
      await api(`/api/videos/${info.id}/title`, "PUT", { title: input.value });
      renaming = false;
      shown = ""; // draw the list again, even if the name stayed the same
    });
  });

  renaming = true;
  title.replaceWith(form);
  item.classList.add("renaming"); // hides Rename and Remove, so the box has room
  input.select();
}

function drawVideo(info) {
  const item = make("li");

  if (info.live && info.ready) {
    const box = make("div", info.problem || "Live");
    box.className = info.problem ? "waiting error" : "waiting live";
    item.append(box);
  } else if (info.ready) {
    const picture = make("video");
    picture.src = `/video/${info.id}.mp4#t=1`;
    picture.preload = "metadata";
    picture.muted = true;
    item.append(picture);
  } else {
    // A camera that has not started yet has no progress, so call it waiting.
    const progress = info.progress ?? { text: "Waiting" };
    const box = make("div", progressText(progress));
    box.className = progress.failed ? "waiting error" : "waiting";
    item.append(box);
  }

  const about = make("div");
  const title = make("h2", info.title);
  about.append(title);
  const ticks = make("div");
  ticks.className = "ticks";
  ticks.append(...featureTicks(info.features));
  ticks.addEventListener("change", () => run(() => api(`/api/videos/${info.id}/features`, "PUT", ticked(ticks))));
  about.append(ticks);

  const side = make("select");
  side.append(...sideOptions(info.side));
  side.addEventListener("change", () => run(() => api(`/api/videos/${info.id}/side`, "PUT", { side: side.value })));
  const sideLabel = make("label", "Zone ");
  sideLabel.className = "side-pick";
  sideLabel.append(side);
  about.append(sideLabel);

  if (info.ready) {
    const links = make("p");
    for (const page of PAGES.filter(page => info.features.includes(page.id))) {
      const link = make("a", `Open ${page.name.toLowerCase()}`);
      link.href = `${page.id}.html?video=${info.id}`;
      links.append(link);
    }
    links.className = "links";
    about.append(links);
  }
  item.append(about);

  const remove = make("button", "Remove");
  remove.addEventListener("click", () => {
    const question = info.live
      ? `Remove "${info.title}" from the list? The dashboard stops watching it.`
      : `Remove "${info.title}" from the list? Its video stays on this Mac.`;
    if (confirm(question)) run(() => api(`/api/videos/${info.id}`, "DELETE"));
  });
  const rename = make("button", "Rename");
  rename.addEventListener("click", () => startRename(info, title));

  const buttons = make("div");
  buttons.className = "buttons";
  buttons.append(rename, remove);
  item.append(buttons);
  return item;
}

let shown = "";
let chosenSide = localStorage.getItem("cameras:side") ?? ""; // North, South, East, West, or "" for all

function chooseSide(side) {
  chosenSide = side;
  localStorage.setItem("cameras:side", side);
  shown = ""; // draw the list again for the new zone
  run(() => {});
}

async function showVideos() {
  const videos = await api("/api/videos");
  const latest = JSON.stringify(videos);
  if (latest === shown) return; // nothing changed, so leave the page alone
  shown = latest;

  drawSideChoice(find("sides"), videos, chosenSide, chooseSide);
  const inSide = chosenSide ? videos.filter(info => info.side === chosenSide) : videos;
  find("videos").replaceChildren(...inSide.map(drawVideo));
  find("side-empty").hidden = inSide.length > 0 || videos.length === 0;
  find("side-empty").textContent = `No camera is in the ${chosenSide} zone yet. Choose "All zones", then pick a zone for a camera.`;
}

// Do something, then refresh the list. Show the reason if it fails.
async function run(action) {
  try {
    await action();
    await showVideos();
    find("message").textContent = "";
  } catch (error) {
    find("message").textContent = error.message;
  }
}

// ---------- The form ----------

const TYPES = {
  file: {
    label: "Video file path",
    example: "/Users/name/Desktop/food_court.mp4",
    help: 'In Finder, right-click the file, hold the Option key, then choose "Copy as Pathname".',
    seconds: "Enter 0 for the whole video. On this Mac, 30 seconds of video takes about 15 minutes with Best and 5 with Fast.",
  },
  live: {
    label: "RTSP address",
    example: "rtsp://user:password@192.168.1.64:554/stream",
    help: "This Mac must be on the same network as the camera. The pages show what the camera sees now, and the last 5 minutes.",
    seconds: "This Mac checks about 2 pictures a second, so people who walk past quickly may be missed. Fast checks more pictures than Best.",
  },
  rtsp: {
    label: "RTSP address",
    example: "rtsp://user:password@192.168.1.64:554/stream",
    help: "This Mac must be on the same network as the camera.",
    seconds: "Records this many seconds (up to 300), then finds the people. 30 seconds takes about 8 minutes with Best and 3 with Fast.",
  },
};

function showType() {
  const type = TYPES[form.elements.type.value];
  find("path-label").textContent = type.label;
  find("path-help").textContent = type.help;
  find("seconds-help").textContent = type.seconds;
  find("seconds-field").hidden = type === TYPES.live;
  form.elements.path.placeholder = type.example;

  // The browser checks this before sending the form
  const camera = type !== TYPES.file;
  form.elements.path.pattern = camera ? "\\s*rtsps?://.+" : ".+";
  form.elements.path.title = camera ? "Start with rtsp://" : "";
}

form.elements.type.addEventListener("change", showType);
showType();

// ANPR is extra work for the Mac, so it is only on when asked for
find("feature-choices").append(...featureTicks(PAGES.map(page => page.id).filter(id => id !== "anpr")));
form.elements.side.append(...sideOptions(""));

form.addEventListener("submit", async event => {
  event.preventDefault();
  const button = form.querySelector(".main-button");
  button.disabled = true;
  button.textContent = "Checking...";
  find("add-error").textContent = "";
  try {
    await api("/api/videos", "POST", {
      title: form.elements.title.value.trim(),
      path: form.elements.path.value.trim(),
      note: form.elements.note.value.trim(),
      features: ticked(find("feature-choices")),
      seconds: Number(form.elements.seconds.value),
      detail: form.elements.detail.value,
      live: form.elements.type.value === "live",
      side: form.elements.side.value,
    });
    // If the list shows one zone, show the zone of the new camera, so it doesn't seem lost
    if (chosenSide && form.elements.side.value !== chosenSide) chooseSide(form.elements.side.value);
    form.reset();
    showType();
    await showVideos();
  } catch (error) {
    find("add-error").textContent = error.message;
  }
  button.disabled = false;
  button.textContent = "Add camera";
});

run(() => {});
// Keeps the progress up to date, unless this page is hidden behind the full-screen copy,
// a camera is being renamed, or a zone list is open (drawing again would close it).
const choosingZone = () => document.activeElement?.closest(".side-pick");
setInterval(() => { if (!resting && !renaming && !choosingZone()) run(() => {}); }, 2000);

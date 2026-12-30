// Dashboard: the main numbers, four charts, what needs attention, then one card per camera.
// A live camera covers the last few minutes. A recorded video covers the whole video.

const REFRESH_SECONDS = 5;

const asTime = seconds => seconds < 120 ? `${Math.round(seconds)} s` : `${Math.round(seconds / 60)} min`;
const asClock = seconds => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`; // 75 -> "1:15"
const sum = list => list.reduce((total, number) => total + number, 0);
const plural = (count, word) => `${count} ${count === 1 ? word : word === "person" ? "people" : word + "s"}`;
const pageLink = (camera, pageId) => `${pageId}.html?video=${encodeURIComponent(camera.id)}`;
const hasAlert = camera => (camera.numbers?.queue ?? []).some(queue => queue.alert_now) ||
                           (camera.numbers?.anpr ?? []).some(road => road.watched.length);

let latest = [];                                              // the cameras from the last answer
let chosenCamera = localStorage.getItem("dashboard:camera");  // the camera of the "over time" chart
let chosenSide = localStorage.getItem("dashboard:side") ?? ""; // North, South, East, West, or "" for all

// Only the cameras of the chosen zone
const inChosenSide = cameras => chosenSide ? cameras.filter(camera => camera.side === chosenSide) : cameras;

// ---------- Top: greeting and tiles ----------

async function sayHello() {
  const { user } = await session;
  if (!user) return;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  find("greeting").textContent = `${greeting},`;   // the small first row
  find("hello").textContent = `${user.name}.`;     // the big second row
}

function tile(iconName, label, value, detail, tone = "") {
  const box = make("div");
  box.className = `tile ${tone}`;
  const chip = make("span");
  chip.className = "chip";
  chip.append(icon(iconName));
  const name = make("dt");
  name.append(chip, label);
  box.append(name, make("dd", value), make("p", detail));
  return box;
}

function drawTiles(cameras) {
  const ready = cameras.filter(camera => camera.numbers);
  const all = feature => ready.flatMap(camera => camera.numbers[feature] ?? []);
  const lines = all("footfall");
  const stays = all("dwell");
  const queues = all("queue");
  const roads = all("anpr");
  const alerts = queues.filter(queue => queue.alert_now).length;

  const visitors = sum(stays.map(zone => zone.visitors));
  const averageStay = visitors ? Math.round(sum(stays.map(zone => zone.average * zone.visitors)) / visitors) : 0;

  find("tiles").replaceChildren(
    tile("people", "People in view now", sum(ready.map(camera => camera.numbers.people_now)),
         `on ${plural(ready.length, "camera")}`),
    tile("footfall", "People counted at lines", sum(lines.map(line => line.in + line.out)),
         `${sum(lines.map(line => line.in))} in, ${sum(lines.map(line => line.out))} out`),
    tile("dwell", "Average stay", asTime(averageStay),
         `${plural(visitors, "visitor")} in ${plural(stays.length, "zone")}`),
    tile(alerts ? "alert" : "queue", "Queue alerts now", alerts,
         `${plural(queues.length, "queue")} watched`, alerts ? "alert" : "good"),
  );
  if (roads.length) {
    const watched = sum(roads.map(road => road.watched.length));
    find("tiles").append(tile(watched ? "alert" : "anpr", "Vehicles read", sum(roads.map(road => road.vehicles)),
                              `${plural(watched, "watchlist plate")} seen`, watched ? "alert" : ""));
  }
}

// ---------- Charts ----------

const MOST_BARS = 8; // with more bars than this, the names under them no longer fit

// Name a zone under a chart: the camera's name, with the zone's name in front when the camera has several.
const zoneLabel = (camera, zone, zones) => zones.length > 1 ? `${zone.name}, ${camera.title}` : camera.title;

// The biggest first, and nothing that is still at zero.
const biggestFirst = (rows, size) =>
  rows.filter(row => size(row) > 0).sort((a, b) => size(b) - size(a)).slice(0, MOST_BARS);

// A ring is only easy to read with a few slices, so the smallest cameras are added up as one.
function biggestFive(cameras) {
  const sorted = [...cameras].sort((a, b) => b.numbers.people_now - a.numbers.people_now);
  if (sorted.length <= 6) return cameras.map(camera => [camera.title, camera.numbers.people_now]);
  const others = sum(sorted.slice(5).map(camera => camera.numbers.people_now));
  return [...sorted.slice(0, 5).map(camera => [camera.title, camera.numbers.people_now]), ["Other cameras", others]];
}

function drawCharts(cameras) {
  const ready = cameras.filter(camera => camera.numbers);
  for (const id of ["chart-trend", "chart-now", "chart-footfall", "chart-stay"]) find(id).hidden = ready.length === 0;
  if (ready.length === 0) return;

  const chosen = ready.find(camera => camera.id === chosenCamera) ?? ready[0];
  const trend = chosen.numbers.trend;
  drawChart(find("chart-trend"), {
    id: "trend",
    title: "People in view over time",
    note: chosen.live ? `Live camera, last ${asTime(chosen.numbers.seconds)}` : `Recorded video, ${asTime(chosen.numbers.seconds)} long`,
    labels: trend.map(step => asClock(step.seconds)),
    series: [{ name: "People in view", values: trend.map(step => step.people) }],
    types: ["area", "line", "bars"],
    height: 300,
    picker: {
      label: "Camera",
      options: ready.map(camera => ({ value: camera.id, text: camera.title })),
      value: chosen.id,
      onChange: id => {
        chosenCamera = id;
        localStorage.setItem("dashboard:camera", id);
        drawCharts(inChosenSide(latest));
      },
    },
  });

  const inView = biggestFive(ready);
  drawChart(find("chart-now"), {
    id: "now",
    title: "People in view now",
    note: "Share of each camera",
    labels: inView.map(([name]) => name),
    series: [{ name: "People in view", values: inView.map(([, people]) => people) }],
    types: ["ring", "pie", "rows", "bars"],
    unit: "people",
  });

  const lines = biggestFirst(ready.flatMap(camera => (camera.numbers.footfall ?? []).map(line =>
    ({ label: zoneLabel(camera, line, camera.numbers.footfall), in: line.in, out: line.out }))), line => line.in + line.out);
  drawChart(find("chart-footfall"), {
    id: "footfall",
    title: "Footfall by counting line",
    note: "People who crossed each line, busiest first",
    labels: lines.map(line => line.label),
    series: [{ name: "In", values: lines.map(line => line.in) }, { name: "Out", values: lines.map(line => line.out) }],
    types: ["bars", "rows"],
  });

  const stays = biggestFirst(ready.flatMap(camera => (camera.numbers.dwell ?? []).map(zone =>
    ({ label: zoneLabel(camera, zone, camera.numbers.dwell), average: zone.average }))), zone => zone.average);
  drawChart(find("chart-stay"), {
    id: "stay",
    title: "Average stay by zone",
    note: "Seconds spent in each dwell zone, longest first",
    labels: stays.map(zone => zone.label),
    series: [{ name: "Average stay", values: stays.map(zone => zone.average) }],
    types: ["bars", "rows", "line"],
    unit: "s",
  });
}

// ---------- What needs attention ----------

// Queues over their limit, watchlist plates and cameras that stopped working, each with a link to look into it.
function drawAttention(cameras) {
  const items = [];
  for (const camera of cameras) {
    for (const queue of camera.numbers?.queue ?? []) {
      if (queue.alert_now) {
        items.push([`${queue.name} on ${camera.title}: ${queue.now} people waiting (limit ${queue.limit})`,
                    pageLink(camera, "queue"), "Open queue alert"]);
      }
    }
    for (const road of camera.numbers?.anpr ?? []) {
      for (const plate of road.watched) {
        items.push([`Watchlist plate ${plate} seen at ${road.name} on ${camera.title}`, pageLink(camera, "anpr"), "Open ANPR"]);
      }
    }
    if (camera.problem) items.push([`${camera.title}: ${camera.problem}`, "cameras.html", "Open cameras"]);
  }

  const box = find("attention");
  const heading = make("h2");
  box.classList.toggle("clear", items.length === 0);
  if (items.length === 0) {
    heading.append(icon("allClear"), "All clear");
    box.replaceChildren(heading, make("p", "No queue is over its limit and no watchlist plate was seen."));
    box.lastChild.className = "note";
    return;
  }

  heading.append(icon("alert"), `Needs attention (${items.length})`);
  const list = make("ul");
  for (const [text, href, linkText] of items) {
    const item = make("li", text);
    const link = make("a", linkText);
    link.href = href;
    item.append(link);
    list.append(item);
  }
  box.replaceChildren(heading, list);
}

// ---------- One card per camera ----------

// One zone: its name and a big value, then an optional bar (0 to 100) and a short explanation.
function zoneRow(name, value, detail, { bar, alert } = {}) {
  const item = make("li");
  if (alert) item.className = "alert";
  item.append(make("span", name), make("b", value));
  if (bar !== undefined) {
    const track = make("span");
    track.className = "bar";
    const fill = make("i");
    fill.style.width = `${Math.min(bar, 100)}%`;
    track.append(fill);
    item.append(track);
  }
  item.append(make("small", detail));
  return item;
}

function block(camera, pageId, title, rows) {
  const section = make("section");
  section.className = "block";
  const heading = make("div");
  heading.className = "block-top";
  const link = make("a", "Open");
  link.href = pageLink(camera, pageId);
  heading.append(make("h3", title), link);
  const list = make("ul");
  list.className = "zone-rows";
  list.append(...rows);
  section.append(heading, list);
  return section;
}

function drawCamera(camera) {
  const card = make("article");
  card.className = hasAlert(camera) ? "camera-card has-alert" : "camera-card";

  const top = make("div");
  top.className = "card-top";
  const kind = make("span", camera.live ? "Live" : "Recorded");
  kind.className = camera.live ? "kind live" : "kind";
  top.append(make("h2", camera.title), kind);
  if (camera.side) {
    const where = make("span", `${camera.side} zone`);
    where.className = "kind";
    top.append(where);
  }
  card.append(top);

  const numbers = camera.numbers;
  if (!numbers) {
    const reason = camera.features.length === 0 ? "No features are switched on for this camera." : "Getting ready...";
    card.append(make("p", camera.problem || reason));
    return card;
  }

  const about = camera.live ? `last ${asTime(numbers.seconds)}` : `whole video (${asTime(numbers.seconds)})`;
  const info = make("p", `${plural(numbers.people_now, "person")} in view now. Numbers cover the ${about}.`);
  info.className = "note";
  card.append(info);

  const blocks = make("div");
  blocks.className = "blocks";
  if (numbers.queue) {
    blocks.append(block(camera, "queue", "Queue alert", numbers.queue.map(queue =>
      zoneRow(queue.name, `${queue.now} waiting`,
              queue.alert_now ? `Over the limit. Alert at ${queue.rule}.` : `OK. Alert at ${queue.rule}.`,
              { bar: queue.now / queue.limit * 100, alert: queue.alert_now }))));
  }
  if (numbers.footfall) {
    blocks.append(block(camera, "footfall", "Footfall", numbers.footfall.map(line =>
      zoneRow(line.name, `${line.in + line.out} people`,
              `${line.in_name}: ${line.in}. ${line.out_name}: ${line.out}.`))));
  }
  if (numbers.dwell) {
    blocks.append(block(camera, "dwell", "Dwell time", numbers.dwell.map(zone =>
      zoneRow(zone.name, `${asTime(zone.average)} avg`,
              `${plural(zone.visitors, "visitor")}, ${zone.now} there now, longest ${asTime(zone.longest)}.`))));
  }
  if (numbers.anpr) {
    blocks.append(block(camera, "anpr", "ANPR", numbers.anpr.map(road => {
      const newest = road.latest.length ? `Latest: ${road.latest.toReversed().join(", ")}.` : "No plates read yet.";
      const alerts = [...road.watched.map(plate => `${plate} is on the watchlist.`),
                      ...road.too_long.map(plate => `${plate} stayed too long.`)];
      return zoneRow(road.name, plural(road.vehicles, "vehicle"), [...alerts, newest].join(" "),
                     { alert: alerts.length > 0 });
    })));
  }
  if (numbers.heatmap) {
    blocks.append(block(camera, "heatmap", "Heatmap", numbers.heatmap.map(zone =>
      zoneRow(zone.name, `${zone.share}%`, "of everyone seen was in this zone.", { bar: zone.share }))));
  }
  card.append(blocks);
  return card;
}

// ---------- Putting it together ----------

function chooseSide(side) {
  chosenSide = side;
  localStorage.setItem("dashboard:side", side);
  drawAll(latest);
}

function drawAll(all) {
  latest = all;
  drawSideChoice(find("sides"), all, chosenSide, chooseSide);

  const cameras = inChosenSide(all);
  drawTiles(cameras);
  drawCharts(cameras);
  drawAttention(cameras);

  if (cameras.length === 0) {
    const text = all.length === 0
      ? "No camera is set up yet. Add one on the Cameras page."
      : `No camera is in the ${chosenSide} zone yet. Choose a zone for a camera on the Cameras page.`;
    const empty = make("p", text);
    empty.className = "empty";
    find("cameras").replaceChildren(empty);
  } else {
    // Cameras with a queue alert come first
    const sorted = [...cameras].sort((a, b) => hasAlert(b) - hasAlert(a));
    find("cameras").replaceChildren(...sorted.map(drawCamera));
  }
}

async function refresh() {
  if (resting) return; // hidden behind the full-screen copy, which does its own updating
  try {
    const cameras = await api("/api/summary");
    find("error").textContent = "";
    drawAll(cameras);
    // Kept so the page can show these numbers at once when the user comes back to it
    sessionStorage.setItem("dashboard:last", JSON.stringify({ cameras, time: Date.now() }));
    // Kept short, so the words stay in the clear sky beside the wing
    find("updated").textContent = `Your cameras at a glance. Updated ${new Date().toLocaleTimeString()}.`;
  } catch (error) {
    find("error").textContent = error.message;
  }
  setTimeout(refresh, REFRESH_SECONDS * 1000);
}

const last = JSON.parse(sessionStorage.getItem("dashboard:last"));
if (last) {
  drawAll(last.cameras);
  find("updated").textContent = `Showing numbers from ${new Date(last.time).toLocaleTimeString()}. Updating...`;
} else {
  find("updated").textContent = "Loading the latest numbers...";
}
sayHello();
refresh();

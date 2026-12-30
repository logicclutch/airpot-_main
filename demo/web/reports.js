// Reports page: choose a camera, an analytic, a zone and a day, look at the numbers, then download them.
// "All cameras" or "All analytics" gives one report over several.

const ALL = "all";
const form = find("choose");
let cameras = [];
let charts = []; // [box, chart] for every graph of the report on screen

// The tiles under "Chart type". A tile draws every graph in its shape, where the graph can take it.
// "Best fit" leaves each graph in the shape that suits its numbers.
const SHAPES = [
  { type: "", name: "Best fit", drawing: "shapeBest" },
  { type: "line", name: "Line", drawing: "shapeLine" },
  { type: "area", name: "Filled line", drawing: "shapeArea" },
  { type: "bars", name: "Columns", drawing: "shapeBars" },
  { type: "rows", name: "Bars", drawing: "shapeRows" },
  { type: "ring", name: "Doughnut", drawing: "shapeRing" },
  { type: "pie", name: "Pie", drawing: "shapePie" },
  { type: "grid", name: "Heat grid", drawing: "shapeGrid" },
  { type: "table", name: "Table", drawing: "shapeTable" },
];
let chosenShape = localStorage.getItem("reports:shape") ?? "";
if (!SHAPES.some(tile => tile.type === chosenShape)) chosenShape = "";

function chosen() {
  return {
    camera: form.elements.camera.value,
    feature: form.elements.feature.value,
    day: form.elements.day.value,
    zone: form.elements.zone.value, // "" means every zone
  };
}

// For example /api/reports/food_court/queue.pdf?day=2026-12-18&zone=Gate+4
function address(choice, ending = "") {
  const query = new URLSearchParams({ day: choice.day });
  if (choice.zone) query.set("zone", choice.zone);
  return `/api/reports/${choice.camera}/${choice.feature}${ending}?${query}`;
}

function hideReport() {
  find("report").hidden = true;
  find("error").textContent = "";
}

// The cameras the report is about: every one, or the chosen one
function chosenCameras() {
  const { value } = form.elements.camera;
  return value === ALL ? cameras : cameras.filter(camera => camera.id === value);
}

// Only the analytics these cameras are used for
function fillFeatures() {
  const used = chosenCameras().flatMap(camera => camera.features);
  const pages = PAGES.filter(page => used.includes(page.id));
  const select = form.elements.feature;
  const before = select.value;
  select.replaceChildren(new Option("All analytics", ALL), ...pages.map(page => new Option(page.name, page.id)));
  select.value = before === ALL || pages.some(page => page.id === before) ? before : pages[0].id;
  fillZones();
}

// "All zones", then each zone of the chosen analytic. Heatmap zones that are left out aren't measured.
// A zone belongs to one camera and one analytic, so a report over several always has every zone.
function fillZones() {
  const { camera, feature, zone } = form.elements;
  const several = camera.value === ALL || feature.value === ALL;
  const zones = several ? [] : chosenCameras()[0][feature.value].zones.filter(zone => !zone.leave_out);
  zone.replaceChildren(new Option("All zones", ""), ...zones.map(zone => new Option(zone.name, zone.name)));
  zone.disabled = several;
}

// The date box only allows days with something saved, and starts on the newest
async function fillDays() {
  const days = await api(`/api/reports/${form.elements.camera.value}/days`);
  const input = form.elements.day;
  input.max = days[0] ?? "";
  input.min = days.at(-1) ?? "";
  input.value = days[0] ?? "";

  let help = `Saved: ${days.length} days, from ${days.at(-1)} to ${days[0]}. Days the camera was off have nothing to show.`;
  if (days.length === 0) help = "Nothing is saved yet. A live camera saves while server.py is running.";
  if (days.length === 1) help = `Saved: ${days[0]}.`;
  if (form.elements.camera.value === ALL) help += " A recorded video is always included, on the day it was added.";
  find("day-help").textContent = help;
}

// ---------- The pieces of a report ----------

function summaryBoxes(summary) {
  const list = make("dl");
  list.className = "summary";
  for (const [label, value] of summary) {
    const box = make("div");
    box.append(make("dt", label), make("dd", value));
    list.append(box);
  }
  return list;
}

// Empty boxes for now. drawGraphs fills them once the report is on the page,
// because a graph measures its box to know how wide to be.
function chartBoxes(list, note) {
  const row = make("div");
  row.className = "report-charts";
  for (const chart of list) {
    const box = make("article");
    row.append(box);
    charts.push([box, { ...chart, note }]);
  }
  return row;
}

// A graph as the chosen tile wants it: that shape first, when the graph can take it.
// The id has the tile in it, so what "Customise" changes is remembered for each tile on its own.
function shaped(chart) {
  const id = `report:${chosenShape}:${chart.title}`;
  if (chosenShape === "table") return { ...chart, id, table: true };
  if (!chart.types.includes(chosenShape)) return { ...chart, id };
  return { ...chart, id, types: [chosenShape, ...chart.types.filter(type => type !== chosenShape)] };
}

// A box keeps the shape it was first drawn in, so every graph gets a new box when another tile is chosen.
function drawGraphs() {
  charts = charts.map(([box, chart]) => {
    const fresh = make("article");
    box.replaceWith(fresh);
    drawChart(fresh, shaped(chart));
    return [fresh, chart];
  });
}

function drawShapeTiles() {
  find("shapes").replaceChildren(...SHAPES.map(({ type, name, drawing }) => {
    const tile = make("button");
    tile.type = "button";
    tile.append(icon(drawing), name);
    tile.setAttribute("aria-pressed", type === chosenShape);
    tile.addEventListener("click", () => {
      chosenShape = type;
      localStorage.setItem("reports:shape", type);
      drawShapeTiles();
      drawGraphs();
    });
    return tile;
  }));
}

// A small title, then the table
function table(title, columns, rows) {
  const head = make("tr");
  head.append(...columns.map(name => make("th", name)));
  const thead = make("thead");
  thead.append(head);

  const body = make("tbody");
  for (const row of rows) {
    const line = make("tr");
    line.append(...row.map(value => make("td", value)));
    body.append(line);
  }

  const table = make("table");
  table.className = "report-table";
  table.append(thead, body);
  const scroll = make("div");
  scroll.className = "table-scroll";
  scroll.append(table);
  return [make("h3", title), scroll];
}

// Each camera's picture has its own address, so it is fetched after the numbers
function picture(report, zone) {
  const image = make("img");
  image.className = "report-picture";
  image.src = address({ camera: report.id, feature: report.feature, day: report.day, zone }, ".jpg");
  image.alt = report.picture_title;
  const caption = make("figcaption", report.picture_title);
  caption.className = "note";

  const figure = make("figure");
  figure.className = "report-figure";
  figure.append(image, caption);
  return figure;
}

function notes(list) {
  const box = make("div");
  box.className = "note report-notes";
  box.append(...list.map(note => make("p", note)));
  return box;
}

// Everything about one camera and one analytic
function cameraReport(report, zone) {
  const parts = [
    summaryBoxes(report.summary),
    chartBoxes(report.charts, `${report.camera}, ${report.day_text}`),
    ...table("Zone by zone", report.zone_columns, report.zone_rows),
    ...table(report.rows_title ?? "Hour by hour", report.columns, report.rows),
  ];
  if (report.picture) parts.push(picture(report, zone));
  parts.push(notes(report.notes));
  return parts;
}

// One part of a report over several cameras: a title, a line about it, then what belongs under it
function part(title, about, children) {
  const section = make("section");
  section.className = "report-part";
  const line = make("p", about);
  line.className = "note";
  section.append(make("h2", title), line, ...children);
  return section;
}

// A report over several cameras has a group for each analytic.
// A group shows its cameras side by side first, then each camera's own report.
function groupParts(group, report) {
  const parts = [];
  if (group.overview) {
    parts.push(part(`${group.title}: cameras side by side`, `${group.reports.length} cameras`, [
      summaryBoxes(group.overview.summary),
      chartBoxes(group.overview.charts, report.day_text),
      ...table("Camera by camera", group.overview.columns, group.overview.rows),
    ]));
  }
  for (const one of group.reports) {
    parts.push(part(`${group.title}: ${one.camera}`, `${one.zone}, ${one.day_text}`, cameraReport(one, "")));
  }
  return parts;
}

function drawReport(report, choice) {
  find("report-title").textContent = report.title;
  find("report-for").textContent = `${report.camera}, ${report.zone}, ${report.day_text}`;
  find("pdf").href = address(choice, ".pdf");
  find("csv").href = address(choice, ".csv");

  charts = [];
  if (report.groups) {
    const parts = report.groups.flatMap(group => groupParts(group, report));
    find("report-body").replaceChildren(...parts, notes(report.notes));
  } else {
    find("report-body").replaceChildren(...cameraReport(report, choice.zone));
  }

  find("report").hidden = false;
  drawGraphs();
}

async function showReport(event) {
  event.preventDefault();
  hideReport();
  const button = form.querySelector(".main-button");
  button.disabled = true;
  button.textContent = "Working it out...";  // a whole day, or every camera, takes a few seconds

  try {
    const choice = chosen();
    drawReport(await api(address(choice)), choice);
  } catch (error) {
    find("error").textContent = error.message;
  }
  button.disabled = false;
  button.textContent = "Show report";
}

async function start() {
  try {
    cameras = (await api("/api/videos")).filter(camera => camera.features.length > 0);
    if (cameras.length === 0) {
      find("error").textContent = "No camera is set up yet. Add one on the Cameras page.";
      return;
    }
    const select = form.elements.camera;
    select.replaceChildren(new Option("All cameras", ALL), ...cameraOptions(cameras)); // grouped by zone
    select.value = cameras[0].id;
    fillFeatures();
    await fillDays();
  } catch (error) {
    find("error").textContent = error.message;
  }
}

form.elements.camera.addEventListener("change", () => {
  hideReport();
  fillFeatures();
  fillDays().catch(error => { find("error").textContent = error.message; });
});
form.elements.feature.addEventListener("change", () => {
  hideReport();
  fillZones();
});
form.elements.zone.addEventListener("change", hideReport);
form.elements.day.addEventListener("change", hideReport);
form.addEventListener("submit", showReport);

drawShapeTiles();
start();

// Used by every page: the side bar, the top strip, the footer, and talking to the server.

const PAGES = [
  { id: "footfall", name: "Footfall" },
  { id: "heatmap", name: "Heatmap" },
  { id: "dwell", name: "Dwell time" },
  { id: "queue", name: "Queue alert" },
  { id: "anpr", name: "ANPR" },
];
const OTHER_PAGES = { dashboard: "Dashboard", reports: "Reports", videos: "Cameras" };

// Small line drawings, 24 by 24. Each one is the path of an SVG picture.
const ICONS = {
  dashboard: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  footfall: "M4 8h13M14 5l3 3-3 3M20 16H7M10 13l-3 3 3 3",
  heatmap: "M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0M6 12a6 6 0 1 0 12 0a6 6 0 1 0-12 0M2.5 12a9.5 9.5 0 1 0 19 0a9.5 9.5 0 1 0-19 0",
  dwell: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v5l3 2",
  queue: "M4 8a2 2 0 1 0 4 0a2 2 0 1 0-4 0M10 8a2 2 0 1 0 4 0a2 2 0 1 0-4 0M16 8a2 2 0 1 0 4 0a2 2 0 1 0-4 0M3 19v-3a3 3 0 0 1 6 0v3M9 19v-3a3 3 0 0 1 6 0v3M15 19v-3a3 3 0 0 1 6 0v3",
  anpr: "M3 8h18v8H3zM7 12h2M11 12h2M15 12h2",
  reports: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7",
  videos: "M3 7h12v10H3zM15 10l6-3v10l-6-3",
  people: "M8 8a4 4 0 1 0 8 0a4 4 0 1 0-8 0M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  alert: "M12 4l9 16H3zM12 10v4M12 17v.5",
  allClear: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M8 12l3 3 5-6",
  sliders: "M4 7h10M18 7h2M14 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M4 17h2M10 17h10M6 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
  signOut: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  fullScreen: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  smallScreen: "M9 4v5H4M15 4v5h5M20 15h-5v5M4 15h5v5",
  // The shapes a graph can be drawn in, for the tiles on the Reports page
  shapeBest: "M12 4l1.8 5.2L19 11l-5.2 1.8L12 18l-1.8-5.2L5 11l5.2-1.8zM19 16v4M17 18h4",
  shapeLine: "M4 16l5-6 4 3 7-8",
  shapeArea: "M4 19v-4l5-6 4 3 7-8v15z",
  shapeBars: "M6 20v-7M12 20V5M18 20v-11",
  shapeRows: "M4 6h15M4 12h9M4 18h12",
  shapeRing: "M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
  shapePie: "M12 5a8 8 0 1 0 8 8h-8zM15 3a6 6 0 0 1 6 6h-6z",
  shapeGrid: "M4 4h4v4H4zM10 4h4v4h-4zM16 4h4v4h-4zM4 10h4v4H4zM10 10h4v4h-4zM16 10h4v4h-4zM4 16h4v4H4zM10 16h4v4h-4zM16 16h4v4h-4z",
  shapeTable: "M4 5h16v14H4zM4 10h16M4 14.5h16M10 5v14",
};

const find = id => document.getElementById(id);

// Make an element with text in it. Safe for names typed by the user.
function make(tag, text = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function icon(name) {
  const holder = make("span");
  holder.innerHTML = `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
  return holder.firstChild;
}

async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new Error("The server is not running. Start server.py and try again."); });

  if (response.status === 401) location.replace("login.html"); // signed out, or the server was restarted
  // A crash on the server sends a plain page, not our JSON. Say so plainly
  // instead of the browser's own "string did not match" message.
  const answer = await response.json().catch(() => {
    throw new Error("The server had a problem with this. Look at the Terminal running server.py for the reason.");
  });
  if (response.ok) return answer;

  // "detail" is our own message, or a list when a value was not allowed.
  const { detail } = answer;
  throw new Error(typeof detail === "string" ? detail : `Please check ${detail[0].loc.at(-1)}: ${detail[0].msg}`);
}

// ---------- Zones of the airport ----------
// Each camera can be in the North, South, East or West zone, kept as camera.side.
// The code calls it a side, because "zone" already means an area drawn on the picture.

const SIDES = ["North", "South", "East", "West"];

// A row of buttons: All zones, North, South, East, West, each with its number of cameras.
// Clicking one calls onChoose with that side, or "" for all of them.
function drawSideChoice(holder, cameras, chosen, onChoose) {
  const button = (side, name) => {
    const count = side ? cameras.filter(camera => camera.side === side).length : cameras.length;
    const choice = make("button", name);
    choice.type = "button";
    choice.setAttribute("aria-pressed", String(side === chosen));
    choice.append(make("span", String(count)));
    choice.addEventListener("click", () => onChoose(side));
    return choice;
  };
  holder.replaceChildren(button("", "All zones"), ...SIDES.map(side => button(side, side)));
}

// The cameras for a list box. Once any camera has a zone, they are grouped by zone.
function cameraOptions(cameras, chosenId) {
  const option = camera => new Option(camera.title, camera.id, false, camera.id === chosenId);
  if (!cameras.some(camera => SIDES.includes(camera.side))) return cameras.map(option);

  const groups = [
    ...SIDES.map(side => [`${side} zone`, cameras.filter(camera => camera.side === side)]),
    ["No zone", cameras.filter(camera => !SIDES.includes(camera.side))],
  ];
  return groups.filter(([, list]) => list.length > 0).map(([name, list]) => {
    const group = make("optgroup");
    group.label = name;
    group.append(...list.map(option));
    return group;
  });
}

function drawSideBar() {
  const current = document.body.dataset.page;
  const link = (id, href, text) =>
    `<a href="${href}" ${id === current ? 'aria-current="page"' : ""}>${icon(id).outerHTML}${text}</a>`;

  document.querySelector("header").innerHTML = `
    <a class="brand" href="index.html"><img class="logo" src="logo-light.png" alt="Logic Clutch"></a>
    <p class="product"><b>Vision AI</b>Passenger analytics for airports</p>
    <nav aria-label="Pages">
      ${link("dashboard", "index.html", "Dashboard")}
      <p class="nav-title">Analytics</p>
      ${PAGES.map(page => link(page.id, `${page.id}.html`, page.name)).join("")}
      <p class="nav-title">Manage</p>
      ${link("reports", "reports.html", "Reports")}
      ${link("videos", "cameras.html", "Cameras")}
    </nav>`;

  document.querySelector("footer").innerHTML = `
    <p>Counts are approximate.</p>
    <p>People get a temporary number. No face recognition.</p>`;
}

// The strip above the page: where you are, today's date, who is signed in, and Sign out.
function drawTopStrip() {
  const current = document.body.dataset.page;
  const today = new Date().toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

  const strip = make("div");
  strip.className = "topbar";
  strip.innerHTML = `
    <p class="where">${OTHER_PAGES[current] ?? PAGES.find(page => page.id === current).name}</p>
    <p id="today">${today}</p>
    <div class="person"><span class="initials" id="initials"></span><span><b id="person-name"></b><small id="person-email"></small></span></div>
    <button type="button" id="sign-out">${icon("signOut").outerHTML}Sign out</button>
    <button type="button" id="full-screen"></button>`;
  document.querySelector("main").before(strip);

  find("sign-out").addEventListener("click", async () => {
    await api("/api/logout", "POST");
    location.replace("login.html");
  });
  setUpFullScreen();
}

// ---------- Full screen ----------

// A browser leaves full screen as soon as it opens another page. So the first click opens
// the dashboard again inside a frame that covers this page, and the frame fills the screen.
// After that, pages change inside the frame and full screen stays on.

const FRAME = "big-screen";
const inFrame = window.frameElement?.id === FRAME;
const outside = inFrame ? window.parent : window; // the window that holds the frame
let resting = false;                              // true once this page is hidden behind the frame

function openFrame() {
  const frame = make("iframe");
  frame.id = FRAME;
  frame.title = "Vision AI";
  frame.src = location.href;
  // Keep the address bar and the tab's name in step with the page shown in the frame.
  frame.addEventListener("load", () => {
    history.replaceState(null, "", frame.contentWindow.location.href);
    document.title = frame.contentDocument.title;
  });

  // This copy of the page is no longer seen, so it stops working. Its timers check "resting".
  resting = true;
  for (const video of document.querySelectorAll("video")) video.pause();
  for (const part of document.body.children) part.hidden = true;
  document.body.append(frame);
  return frame;
}

function switchFullScreen() {
  if (outside.document.fullscreenElement) return outside.document.exitFullscreen();
  const frame = outside.document.getElementById(FRAME) ?? openFrame();
  frame.requestFullscreen().catch(() => {}); // the browser said no, so the page stays as it is
}

function setUpFullScreen() {
  const button = find("full-screen");
  if (!outside.document.fullscreenEnabled) { // an iPhone, for one, cannot do this
    button.hidden = true;
    return;
  }

  function drawButton() {
    const on = Boolean(outside.document.fullscreenElement);
    button.replaceChildren(icon(on ? "smallScreen" : "fullScreen"));
    button.title = on ? "Leave full screen" : "Full screen";
    button.ariaLabel = button.title;
  }
  drawButton();
  button.addEventListener("click", switchFullScreen);

  // Esc also leaves full screen, so the button listens for the change instead of guessing.
  // A page inside the frame listens on the outside window, and stops when it is replaced.
  outside.document.addEventListener("fullscreenchange", drawButton);
  addEventListener("pagehide", () => outside.document.removeEventListener("fullscreenchange", drawButton));
}

function showPerson({ user }) {
  if (!user) return location.replace("login.html");
  find("person-name").textContent = user.name;
  find("person-email").textContent = user.email;
  find("initials").textContent = user.name.split(/\s+/).map(word => word[0]).slice(0, 2).join("").toUpperCase();
}

drawSideBar();
drawTopStrip();

// Who is signed in. A page that needs the name can wait for it: const { user } = await session;
const session = api("/api/session");
session.then(showPerson).catch(() => {}); // if the server is down, the page's own request says so

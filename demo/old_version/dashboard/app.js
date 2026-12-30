// DATA comes from data.js, which build_page.py writes.
const { concourse, queue } = DATA;
const find = id => document.getElementById(id);
const concourseVideo = find("concourse-video");
const queueVideo = find("queue-video");

// ---------- Play and pause ----------
function play(video) {
  video.play().catch(() => {}); // the browser may block autoplay
}

function setUpPause(video) {
  const button = video.parentElement.querySelector(".pause");
  const toggle = () => video.paused ? play(video) : video.pause();
  button.addEventListener("click", toggle);
  video.addEventListener("click", toggle);
  video.addEventListener("play", () => button.textContent = "Pause");
  video.addEventListener("pause", () => button.textContent = "Play");
}

setUpPause(concourseVideo);
setUpPause(queueVideo);

// ---------- Tabs ----------
const tabs = [...document.querySelectorAll("nav button")];

function openTab(chosen) {
  for (const tab of tabs) {
    const panel = find(tab.getAttribute("aria-controls"));
    const isChosen = tab === chosen;
    tab.setAttribute("aria-selected", isChosen);
    panel.hidden = !isChosen;

    const video = panel.querySelector("video");
    if (video && isChosen) play(video);
    if (video && !isChosen) video.pause();
  }
}

tabs.forEach(tab => tab.addEventListener("click", () => openTab(tab)));

// Keys 1, 2 and 3 also switch tabs.
document.addEventListener("keydown", event => {
  const tab = tabs[Number(event.key) - 1];
  if (tab) openTab(tab);
});

// ---------- Footfall ----------
function drawCrossings() {
  const marks = concourse.crossings.map(crossing => {
    const x = crossing.second / concourse.length * 360;
    return `<rect x="${x - 2}" y="6" width="4" height="20" fill="#1c1f23"/>`;
  });
  find("crossings").innerHTML = `
    <rect y="25" width="360" height="1" fill="#1c1f23"/>
    ${marks.join("")}
    <text y="42">0 s</text>
    <text x="360" y="42" text-anchor="end">${concourse.length} s</text>
    <rect id="crossings-now" width="2" height="28" fill="#d92d20"/>`;
}

function showFootfall() {
  const now = concourseVideo.currentTime;
  const soFar = concourse.crossings.filter(crossing => crossing.second <= now);
  find("away").textContent = soFar.filter(crossing => crossing.direction === "up").length;
  find("closer").textContent = soFar.filter(crossing => crossing.direction === "down").length;
  find("crossings-now").setAttribute("x", Math.min(now / concourse.length * 360, 358));
}

// ---------- Dwell time ----------
function drawDwell() {
  const rows = concourse.dwell.map((seconds, i) => `
    <li>
      <span>Person ${i + 1}</span>
      <i style="width: ${seconds / concourse.length * 100}%"></i>
      <span>${seconds} s</span>
    </li>`);
  find("dwell").innerHTML = rows.join("");
}

// ---------- Queue ----------
const CHART = { left: 24, right: 356, top: 10, bottom: 146 };
const lastFrame = queue.people.length - 1;
const mostPeople = queue.longest + 1;

const chartX = frame => CHART.left + frame / lastFrame * (CHART.right - CHART.left);
const chartY = people => CHART.bottom - people / mostPeople * (CHART.bottom - CHART.top);

function drawChart() {
  const line = queue.people.map((people, frame) => `${chartX(frame)},${chartY(people)}`).join(" ");
  const step = chartX(1) - chartX(0);
  const alertBars = queue.alerts.map((on, frame) => on
    ? `<rect x="${chartX(frame)}" y="${CHART.top}" width="${step + 0.3}" height="${CHART.bottom - CHART.top}" fill="#fbd9d5" shape-rendering="crispEdges"/>`
    : "");
  const limit = chartY(queue.rule.people);
  const seconds = Math.round(lastFrame / queue.fps);

  find("chart").innerHTML = `
    ${alertBars.join("")}
    <rect x="${CHART.left}" y="${CHART.bottom}" width="${CHART.right - CHART.left}" height="1" fill="#1c1f23"/>
    <line x1="${CHART.left}" x2="${CHART.right}" y1="${limit}" y2="${limit}" stroke="#d92d20" stroke-dasharray="4 4"/>
    <polyline points="${line}" fill="none" stroke="#1c1f23" stroke-width="2"/>
    <text x="16" y="${limit + 4}" text-anchor="end">${queue.rule.people}</text>
    <text x="16" y="${CHART.bottom + 4}" text-anchor="end">0</text>
    <text x="${CHART.left}" y="164">0 s</text>
    <text x="${CHART.right}" y="164" text-anchor="end">${seconds} s</text>
    <rect id="chart-now" y="${CHART.top}" width="2" height="${CHART.bottom - CHART.top}" fill="#d92d20"/>`;
}

function showQueue() {
  const frame = Math.min(Math.floor(queueVideo.currentTime * queue.fps), lastFrame);
  const alertOn = queue.alerts[frame];
  find("people").textContent = queue.people[frame];
  find("status").classList.toggle("alert", alertOn);
  find("status-text").textContent = alertOn ? "Queue alert" : "Normal";
  find("chart-now").setAttribute("x", chartX(frame));
}

find("chart").addEventListener("click", event => {
  const box = find("chart").getBoundingClientRect();
  const x = (event.clientX - box.left) / box.width * 360;
  const part = (x - CHART.left) / (CHART.right - CHART.left);
  queueVideo.currentTime = Math.min(Math.max(part, 0), 1) * lastFrame / queue.fps;
});

// ---------- Start ----------
find("rule").textContent = `${queue.rule.people} people for ${queue.rule.seconds} s`;
find("longest").textContent = `${queue.longest} people`;
find("alert-time").textContent = `${queue.alert_seconds} s`;
drawCrossings();
drawDwell();
drawChart();

// Keep the numbers in step with whichever video is playing.
function update() {
  showFootfall();
  showQueue();
  requestAnimationFrame(update);
}
update();
openTab(tabs[0]);

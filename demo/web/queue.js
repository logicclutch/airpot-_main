// Queue alert: count the people in each queue and warn when one stays too long.

const CHART = { left: 24, right: 356, top: 8, bottom: 82 };
let queues = []; // for each zone: its results, and the parts of the page that change

const chartX = frameNumber => CHART.left + frameNumber / Math.max(frames.length - 1, 1) * (CHART.right - CHART.left);

async function loadQueue() {
  const results = await api(resultsAddress());
  queues = results.map((result, i) => {
    const zone = settings.zones[i];
    const longest = Math.max(0, ...result.lengths);
    const framesOnAlert = result.alerts.filter(on => on).length;

    const people = make("strong", "0");
    const statusText = make("b", "Normal");
    const words = make("p", "people in the queue");
    words.append(statusText);
    const status = make("div");
    status.className = "status";
    status.append(people, words);

    const chart = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    chart.setAttribute("viewBox", "0 0 360 100");
    chart.setAttribute("role", "img");
    chart.setAttribute("aria-label", `People in ${zone.name} over time`);
    chart.innerHTML = chartPicture(result, Math.max(longest, zone.people) + 1, zone.people);
    jumpOnClick(chart, CHART.left, CHART.right);

    const details = make("dl");
    details.append(
      make("dt", "Alert rule"), make("dd", `${zone.people} people for ${zone.seconds} s`),
      make("dt", "Longest queue"), make("dd", `${longest} people`),
      make("dt", "Time on alert"), make("dd", `${(framesOnAlert / fps).toFixed(1)} s`),
    );

    const item = make("li");
    item.append(make("h2", zone.name), status, chart, details);
    return { item, result, people, status, statusText, now: chart.querySelector(".now") };
  });
  find("zones").replaceChildren(...queues.map(queue => queue.item));
}

// Only numbers go into the chart, never names typed by the user.
function chartPicture(result, mostPeople, limit) {
  const chartY = people => CHART.bottom - people / mostPeople * (CHART.bottom - CHART.top);
  const line = result.lengths.map((people, i) => `${chartX(i)},${chartY(people)}`).join(" ");
  const step = chartX(1) - chartX(0);
  const alertBars = result.alerts.map((on, i) => on
    ? `<rect x="${chartX(i)}" y="${CHART.top}" width="${step + 0.3}" height="${CHART.bottom - CHART.top}" fill="#ffe3a6" shape-rendering="crispEdges"/>`
    : "");
  const limitY = chartY(limit);

  return `
    ${alertBars.join("")}
    <rect x="${CHART.left}" y="${CHART.bottom}" width="${CHART.right - CHART.left}" height="1" fill="#b9c8d9"/>
    <line x1="${CHART.left}" x2="${CHART.right}" y1="${limitY}" y2="${limitY}" stroke="#8a4b00" stroke-dasharray="4 4"/>
    <polyline points="${line}" fill="none" stroke="#1b64be" stroke-width="2.5" stroke-linejoin="round"/>
    <text x="16" y="${limitY + 4}" text-anchor="end">${limit}</text>
    <text x="16" y="${CHART.bottom + 4}" text-anchor="end">0</text>
    <text x="${CHART.left}" y="98">0 s</text>
    <text x="${CHART.right}" y="98" text-anchor="end">${Math.round(frames.length / fps)} s</text>
    <rect class="now" y="${CHART.top}" width="2" height="${CHART.bottom - CHART.top}" fill="#0f2239"/>`;
}

function drawQueue() {
  const inAnyQueue = queues.flatMap(queue => queue.result.inside[frame]);
  for (const person of frames[frame]) drawBox(person, inAnyQueue.includes(person.id) ? BLUE : "white");
  drawAreas();

  for (const queue of queues) {
    const alertOn = queue.result.alerts[frame];
    queue.people.textContent = queue.result.lengths[frame];
    queue.status.classList.toggle("alert", alertOn);
    queue.statusText.textContent = alertOn ? "Queue alert" : "Normal";
    queue.now.setAttribute("x", chartX(frame));
  }
}

startFeature({
  name: "queue",
  load: loadQueue,
  draw: drawQueue,
  points: zone => zone.area,
  closed: true,
  newZone: name => ({ name, area: [], people: 6, seconds: 5 }),
});

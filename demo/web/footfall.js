// Footfall: count the people who cross each line.

let lines = []; // for each zone: its crossings, and its two numbers on the page

const chartX = frameNumber => frameNumber / Math.max(frames.length - 1, 1) * 360;

async function loadFootfall() {
  const results = await api(resultsAddress());
  lines = results.map((result, i) => {
    const zone = settings.zones[i];
    const { item, numbers } = zoneItem(zone.name, [zone.in_name, zone.out_name]);
    return { item, crossings: result.crossings, wentIn: numbers[0], wentOut: numbers[1] };
  });
  find("zones").replaceChildren(...lines.map(line => line.item));

  const everyCrossing = lines.flatMap(line => line.crossings);
  const marks = everyCrossing.map(crossing => `<rect x="${chartX(crossing.frame) - 2}" y="10" width="4" height="30" rx="2" fill="#1b64be"/>`);
  find("chart").innerHTML = `
    <rect y="40" width="360" height="1" fill="#b9c8d9"/>
    ${marks.join("")}
    <text y="58">0 s</text>
    <text x="360" y="58" text-anchor="end">${(frames.length / fps).toFixed(1)} s</text>
    <rect id="chart-now" y="4" width="2" height="40" fill="#0f2239"/>`;
}

function drawLine(points, name, width) {
  pen.strokeStyle = pen.fillStyle = GREEN;
  pen.lineWidth = width;
  pen.beginPath();
  for (const [x, y] of points) pen.lineTo(x, y);
  pen.stroke();
  if (points.length < 2) return;
  drawName(name, points[0], GREEN);

  // The arrow starts on the middle piece of the line and points to the "in" side
  const middle = Math.floor((points.length - 1) / 2);
  const [x1, y1] = points[middle];
  const [x2, y2] = points[middle + 1];
  pen.fillStyle = GREEN;
  pen.save();
  pen.translate((x1 + x2) / 2, (y1 + y2) / 2);
  pen.rotate(Math.atan2(x2 - x1, y1 - y2));
  pen.fillRect(0, -size(3), size(45), size(6));
  pen.beginPath();
  pen.moveTo(size(70), 0);
  pen.lineTo(size(42), -size(16));
  pen.lineTo(size(42), size(16));
  pen.fill();
  pen.restore();
}

function drawFootfall() {
  for (const person of frames[frame]) drawBox(person, "white");
  settings.zones.forEach((zone, i) => drawLine(pointsOf(zone, i), zone.name, lineWidthOf(i)));

  for (const line of lines) {
    const soFar = line.crossings.filter(crossing => crossing.frame <= frame);
    line.wentIn.textContent = soFar.filter(crossing => crossing.direction === "in").length;
    line.wentOut.textContent = soFar.filter(crossing => crossing.direction === "out").length;
  }
  find("chart-now").setAttribute("x", Math.min(chartX(frame), 358));
}

find("swap").addEventListener("click", () => {
  shape().reverse();
  redraw();
});

jumpOnClick(find("chart"), 0, 360);
startFeature({
  name: "footfall",
  load: loadFootfall,
  draw: drawFootfall,
  points: zone => zone.line,
  closed: false,
  newZone: name => ({ name, line: [], in_name: "In", out_name: "Out" }),
});

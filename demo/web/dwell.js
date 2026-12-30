// Dwell time: how long each person stays in each zone.

let places = []; // for each zone: the seconds so far in every frame, and its "now" number on the page

const inSeconds = number => `${number.toFixed(1)} s`;

async function loadDwell() {
  const results = await api(resultsAddress());
  places = results.map(result => {
    const totals = result.totals; // longest first
    const sum = totals.reduce((total, seconds) => total + seconds, 0);
    const { item, numbers } = zoneItem(result.name, ["in the zone now"]);

    const details = make("dl");
    details.append(
      make("dt", "People who stayed"), make("dd", totals.length),
      make("dt", "Average time"), make("dd", totals.length ? inSeconds(sum / totals.length) : "None"),
      make("dt", "Longest time"), make("dd", totals.length ? inSeconds(totals[0]) : "None"),
    );
    item.append(details);
    return { item, soFar: result.so_far, now: numbers[0] };
  });
  find("zones").replaceChildren(...places.map(place => place.item));
}

function drawDwell() {
  for (const person of frames[frame]) {
    // Someone in two zones at once shows the time of the first one
    const place = places.find(place => person.id in place.soFar[frame]);
    if (place) drawBox(person, BLUE, `${Math.floor(place.soFar[frame][person.id])}s`);
    else drawBox(person, "white");
  }
  drawAreas();
  for (const place of places) place.now.textContent = Object.keys(place.soFar[frame]).length;
}

startFeature({
  name: "dwell",
  load: loadDwell,
  draw: drawDwell,
  points: zone => zone.area,
  closed: true,
  newZone: name => ({ name, area: [] }),
});

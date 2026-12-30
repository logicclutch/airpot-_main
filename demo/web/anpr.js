// Number plates: read the plate of every vehicle in each zone, with when it came in and left.

let roads = []; // for each zone: its vehicles

const clock = seconds => new Date(seconds * 1000).toLocaleTimeString();
const fromStart = seconds => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const timeText = seconds => info.live ? clock(seconds) : fromStart(seconds);
const stayText = seconds => seconds < 60 ? `${Math.round(seconds)} s` : `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;

function plateRow(vehicle) {
  const row = make("li");
  row.className = vehicle.watched || vehicle.too_long ? "plate alert" : "plate";

  const photo = make("img");
  photo.src = `/api/videos/${info.id}/plates/${vehicle.photo}.jpg`;
  photo.alt = `Vehicle ${vehicle.plate}`;
  photo.loading = "lazy";

  const about = make("div");
  about.append(make("strong", vehicle.plate),
    make("span", `${timeText(vehicle.came)} to ${timeText(vehicle.left)} · ${stayText(vehicle.seconds)}`));
  if (vehicle.watched) about.append(make("em", "On watchlist"));
  if (vehicle.too_long) about.append(make("em", "Stayed too long"));
  if (!vehicle.sure) about.append(make("small", "Not sure of every letter"));
  row.append(photo, about);

  if (!info.live) {
    row.title = "Click to see this vehicle in the video";
    row.addEventListener("click", () => video.currentTime = vehicle.came);
  }
  return row;
}

async function loadPlates() {
  const results = await api(resultsAddress());
  roads = results.map(result => {
    const vehicles = result.vehicles;
    const isAlert = vehicle => vehicle.watched || vehicle.too_long;
    const newestFirst = [...vehicles].reverse();
    const alerts = newestFirst.filter(isAlert);
    const { item, numbers } = zoneItem(result.name, ["vehicles", "alerts"]);
    numbers[0].textContent = vehicles.length;
    numbers[1].textContent = alerts.length;

    const list = make("ul");
    list.className = "plates";
    // alerts on top so they are seen first, then the rest, newest first
    list.append(...[...alerts, ...newestFirst.filter(vehicle => !isAlert(vehicle))].map(plateRow));
    if (vehicles.length === 0) list.append(make("li", "No plates read yet."));
    item.append(list);
    return { item, vehicles };
  });
  find("zones").replaceChildren(...roads.map(road => road.item));
}

// A recorded video shows each plate on its vehicle as it drives past.
function drawPlates() {
  drawAreas();
  if (info.live) return;
  const now = frame / fps;
  for (const { vehicles } of roads) {
    for (const vehicle of vehicles) {
      const here = vehicle.path.find(([time]) => Math.abs(time - now) < 0.5);
      if (!here) continue;
      const colour = vehicle.watched || vehicle.too_long ? AMBER : GREEN;
      drawName(vehicle.plate, [here[1] - size(80), here[2] - size(90)], colour);
    }
  }
}

startFeature({
  name: "anpr",
  load: loadPlates,
  draw: drawPlates,
  points: zone => zone.area,
  closed: true,
  newZone: name => ({ name, area: [] }),
});

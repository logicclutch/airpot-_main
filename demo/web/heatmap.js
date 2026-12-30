// Heatmap: the server makes the heat colours, and this page shows them with the numbers for each zone.
// A recorded camera plays its video under the colours. A live camera shows its newest picture
// with the colours painted on, and that picture changes every few seconds.

// The video under the colours, started once.
function startBackdrop() {
  const backdrop = find("backdrop");
  if (info.live || backdrop.src) return;
  backdrop.src = `/video/${info.id}.mp4`;
  backdrop.hidden = false;
  autoplay(backdrop);
}

function loadPicture() {
  return new Promise((done, failed) => {
    const picture = find("picture");
    const kind = info.live ? "heatmap.jpg" : "heat.png";
    picture.onload = done;
    picture.onerror = () => failed(new Error("The heatmap could not be loaded."));
    picture.src = `/api/videos/${info.id}/${kind}?time=${Date.now()}`; // a new address, so it isn't an old copy
  });
}

async function loadHeatmap() {
  startBackdrop();
  const [results] = await Promise.all([api(`/api/videos/${info.id}/heatmap`), loadPicture()]);
  const items = results.map(result => {
    const { item, numbers } = zoneItem(result.name, ["people on average", "of everyone seen"]);
    numbers[0].textContent = result.average;
    numbers[1].textContent = `${result.share}%`;
    return item;
  });
  find("zones").replaceChildren(...items);

  const leftOut = settings.zones.filter(zone => zone.leave_out).map(zone => zone.name);
  find("area-note").textContent = leftOut.length ? `Left out of the picture: ${leftOut.join(", ")}.` : "";
}

startFeature({
  name: "heatmap",
  load: loadHeatmap,
  draw: drawAreas,
  points: zone => zone.area,
  closed: true,
  newZone: name => ({ name, area: [], leave_out: false }),
});

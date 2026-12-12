// englishMap.ts — The trip map's background with English labels: OpenFreeMap's free vector tiles (made from
// OpenStreetMap data, no key), where every name is drawn as its English or Latin form. The plain
// OpenStreetMap picture tiles only have names in the local script (Arabic in Dubai, Thai in Bangkok).
// If the vector map can't run (no WebGL2, or the tile server is down), the caller keeps the picture tiles.
// Called by: components/plan/TripMap.tsx (its own chunk: MapLibre is only downloaded for a trip).
// Calls: maplibre-gl, @maplibre/maplibre-gl-leaflet.
// Tested in: components/plan/englishLabels.test.ts (labels), e2e/trip.spec.ts (a real browser).
import { maplibreGL } from "@maplibre/maplibre-gl-leaflet";
import type L from "leaflet";
import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { englishLabels, type MapStyle } from "./englishLabels";

export const STYLE_URL = "https://tiles.openfreemap.org/styles/bright";

setWorkerUrl(workerUrl);

/** Adds the English-label background under the pins; rejects when it can't be loaded or drawn. */
export async function addEnglishMap(map: L.Map, stillWanted: () => boolean): Promise<void> {
  const response = await fetch(STYLE_URL);
  if (!response.ok) throw new Error(`Map style: HTTP ${response.status}`);
  const style = englishLabels((await response.json()) as MapStyle);
  if (!stillWanted()) return;
  const options = {
    style,
    attributionControl: false,
    canvasContextAttributes: { preserveDrawingBuffer: true }, // so "Download PDF" prints the map too
  };
  maplibreGL(options as unknown as Parameters<typeof maplibreGL>[0]).addTo(map);
}

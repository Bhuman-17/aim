// TripMap.tsx — The trip's map (design V2PlanDetail): OpenStreetMap tiles through Leaflet, one numbered pin
// per day card and a dashed route joining them in day order; zoomed to fit. Loaded lazily (its own chunk,
// with Leaflet's CSS), so pages without a trip never download Leaflet. The © OpenStreetMap contributors
// credit is always visible (Leaflet's attribution control). Animations are off under prefers-reduced-motion.
// The pins are also listed as text next to the map (components/plan/TripPanel.tsx), so nothing is map-only.
// Called by: components/plan/TripPanel.tsx (React.lazy).
// Calls: leaflet.
// Tested in: e2e/trip.spec.ts (a real browser; jsdom can't draw a map), TripPanel.test.tsx mocks it.
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { TripPin } from "../../types/api";

const TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
// Plain text on the map (a tiny link there would be under 44 px); the linked credit sits right below it.
const CREDIT = "&copy; OpenStreetMap contributors";
const TRAVEL = "#EA580C"; // the Travel area colour

export default function TripMap({ lat, lon, pins, place }: { lat: number; lon: number; pins: TripPin[]; place: string }) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!box.current) return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const map = L.map(box.current, {
      scrollWheelZoom: false, // the page scrolls; +/- and pinch zoom the map
      zoomAnimation: !still,
      fadeAnimation: !still,
      markerZoomAnimation: !still,
    });
    map.attributionControl.setPrefix(false);
    L.tileLayer(TILES, { maxZoom: 18, attribution: CREDIT }).addTo(map);
    const points = pins.map((p) => L.latLng(p.lat, p.lon));
    pins.forEach((p, i) => {
      const icon = L.divIcon({
        className: "aim-trip-pin",
        html: `<span>${p.n}</span>`,
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
      L.marker(points[i], { icon, title: `Day ${p.n}: ${p.place}`, alt: `Day ${p.n}: ${p.place}`, keyboard: true })
        .bindTooltip(`Day ${p.n} · ${p.place}`)
        .addTo(map);
    });
    if (points.length > 1) {
      L.polyline(points, { color: TRAVEL, weight: 2, dashArray: "6 6", opacity: 0.9 }).addTo(map);
      map.fitBounds(L.latLngBounds(points), { padding: [28, 28], maxZoom: 14, animate: false });
    } else if (points.length === 1) {
      map.setView(points[0], 13, { animate: false });
    } else {
      map.setView([lat, lon], 11, { animate: false });
    }
    return () => {
      map.remove();
    };
  }, [lat, lon, pins]);

  return (
    <div
      ref={box}
      role="region"
      aria-label={`Map of ${place} with ${pins.length} numbered stops`}
      className="h-64 w-full overflow-hidden rounded-xl border border-border sm:h-72"
      data-testid="trip-map"
    />
  );
}

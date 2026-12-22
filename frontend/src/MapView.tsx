import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import { moment, shown } from "./format";
import { riskSegments, truckPosition } from "./geometry";
import { HeatmapLayer } from "./HeatmapLayer";
import { LEVELS } from "./risk";
import type { Checkpoint, Plan, Route } from "./types";

interface Props {
  plan: Plan | null;
  selected: number;
  onSelect: (id: number) => void;
  hour: number;
  showHeatmap: boolean;
  focus: Checkpoint | null;
}

function popup(checkpoint: Checkpoint, route: Route, timezone: string): HTMLElement {
  const root = document.createElement("div");
  const add = (tag: string, text: string, className = "") => {
    const element = root.appendChild(document.createElement(tag));
    element.textContent = text;
    element.className = className;
    return element;
  };
  add("strong", `Mile ${Math.round(checkpoint.mile)}, ${route.name}`);
  add("div", `ETA ${moment(checkpoint.eta, timezone)}`);
  const level = add("div", LEVELS[checkpoint.level].label, "popup-level");
  level.style.setProperty("--level", LEVELS[checkpoint.level].color);
  add("div", `Wind ${shown(checkpoint.wind_mph, 0)} mph, gusts ${Math.round(checkpoint.gust_mph)} mph`);
  add("div", `Rain ${shown(checkpoint.rain_in_hr, 2)} in/hr, snow ${shown(checkpoint.snow_in_hr, 2)} in/hr`);
  return root;
}

function drawRoute(layer: L.LayerGroup, route: Route, plan: Plan, active: boolean, onSelect: (id: number) => void) {
  const pane = active ? "active-route" : "other-routes";
  const select = () => onSelect(route.id);
  L.polyline(route.geometry, { pane, color: "#ffffff", weight: active ? 10 : 7, opacity: 0.95 }).addTo(layer);
  if (active) {
    for (const { level, points } of riskSegments(route)) {
      L.polyline(points, { pane, color: LEVELS[level].color, weight: 6 }).addTo(layer);
    }
  } else {
    L.polyline(route.geometry, { pane, color: "#5f7a85", weight: 4 }).addTo(layer);
    // A wide invisible line makes the route easy to click.
    L.polyline(route.geometry, { pane, weight: 22, opacity: 0 })
      .on("click", select)
      .bindTooltip(`${route.name}: click to view`, { sticky: true })
      .addTo(layer);
  }
  for (const checkpoint of route.checkpoints) {
    const { label, color } = LEVELS[checkpoint.level];
    const marker = L.circleMarker([checkpoint.lat, checkpoint.lon], {
      pane,
      radius: active ? 6 : 3.5,
      color: active ? "#10272e" : "#ffffff",
      weight: active ? 1.5 : 1,
      fillColor: color,
      fillOpacity: 1,
    }).addTo(layer);
    if (active) {
      marker
        .bindTooltip(`${moment(checkpoint.eta, plan.timezone)}, ${label}`)
        .bindPopup(() => popup(checkpoint, route, plan.timezone));
    } else {
      marker.on("click", select);
    }
  }
}

export function MapView({ plan, selected, onSelect, hour, showHeatmap, focus }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>(null);
  const heatmap = useRef<HeatmapLayer>(null);
  const truck = useRef<L.Marker>(null);

  useEffect(() => {
    const instance = L.map(container.current!, { zoomControl: false }).setView([39.5, -97], 4);
    L.control.zoom({ position: "topright" }).addTo(instance);
    L.control.scale({ position: "bottomright", metric: false }).addTo(instance);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, weather by <a href="https://open-meteo.com/">Open-Meteo</a>',
    }).addTo(instance);
    [["heatmap", 350], ["other-routes", 410], ["active-route", 420]].forEach(([name, z]) => {
      instance.createPane(name as string).style.zIndex = String(z);
    });
    instance.getPane("heatmap")!.style.pointerEvents = "none";
    const observer = new ResizeObserver(() => instance.invalidateSize());
    observer.observe(container.current!);
    map.current = instance;
    return () => {
      observer.disconnect();
      instance.remove();
    };
  }, []);

  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.geometry));
    map.current!.fitBounds(bounds, { paddingTopLeft: [40, 40], paddingBottomRight: [40, 150] });
  }, [plan]);

  useEffect(() => {
    if (!plan) return;
    const layer = L.layerGroup().addTo(map.current!);
    plan.routes.filter((r) => r.id !== selected).forEach((r) => drawRoute(layer, r, plan, false, onSelect));
    drawRoute(layer, plan.routes[selected], plan, true, onSelect);
    const pin = (place: { lat: number; lon: number; label: string }, letter: string) =>
      L.marker([place.lat, place.lon], {
        icon: L.divIcon({ className: "pin", html: letter, iconSize: [26, 26] }),
        title: place.label,
        alt: place.label,
      }).addTo(layer);
    pin(plan.origin, "A");
    pin(plan.destination, "B");
    return () => void layer.remove();
  }, [plan, selected, onSelect]);

  useEffect(() => {
    if (!plan?.heatmap || !showHeatmap) return;
    const layer = new HeatmapLayer(plan.heatmap).addTo(map.current!);
    heatmap.current = layer;
    return () => {
      layer.remove();
      heatmap.current = null;
    };
  }, [plan, showHeatmap]);

  useEffect(() => {
    if (!plan) return;
    const icon = L.divIcon({ className: "truck", html: "<span></span>", iconSize: [22, 22] });
    const marker = L.marker([plan.origin.lat, plan.origin.lon], { icon, interactive: false, zIndexOffset: 1000 });
    truck.current = marker.addTo(map.current!);
    return () => void marker.remove();
  }, [plan]);

  useEffect(() => {
    if (!plan) return;
    heatmap.current?.setHour(hour);
    truck.current?.setLatLng(truckPosition(plan.routes[selected].checkpoints, Date.parse(plan.departure) + hour * 3_600_000));
  }, [plan, selected, hour, showHeatmap]);

  useEffect(() => {
    if (!plan || !focus) return;
    map.current!.panTo([focus.lat, focus.lon]);
    L.popup().setLatLng([focus.lat, focus.lon]).setContent(popup(focus, plan.routes[selected], plan.timezone)).openOn(map.current!);
  }, [plan, selected, focus]);

  return <div ref={container} className="map" role="application" aria-label="Route map" />;
}

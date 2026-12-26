import { useEffect, useRef } from "react";
import L from "leaflet";
import type { Incident } from "../types/api";

const PIN_COLOR: Record<number, string> = {
  5: "#ff505d",
  4: "#f97316",
  3: "#ffd166",
  2: "#1ddc97",
  1: "#4da3ff",
};

interface IncidentMapProps {
  incidents: Incident[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function IncidentMap({ incidents, selectedId, onSelect }: IncidentMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [19.076, 72.8777],
      zoom: 11,
      zoomControl: true,
    });
    const cartoKey = (import.meta.env.VITE_CARTO_API_KEY as string | undefined)?.trim();
    const tileUrl = cartoKey
      ? `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?apikey=${encodeURIComponent(cartoKey)}`
      : "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    L.tileLayer(tileUrl, {
      attribution: cartoKey ? "&copy; OpenStreetMap &copy; CARTO" : "&copy; OpenStreetMap contributors",
      maxZoom: 18,
      className: cartoKey ? "" : "aegis-dark-tiles",
    }).addTo(map);
    markersRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      markersRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = markersRef.current;
    const map = mapRef.current;
    if (!group || !map) return;
    group.clearLayers();

    const mappable = incidents.filter((i) => i.lat !== null && i.lng !== null);
    for (const inc of mappable) {
      const color = PIN_COLOR[inc.triage_severity] ?? "#4da3ff";
      const isSelected = inc.id === selectedId;
      const icon = L.divIcon({
        className: "",
        html: `<div style="
          width:${isSelected ? 34 : 28}px;
          height:${isSelected ? 34 : 28}px;
          border-radius:9999px;
          background:${color};
          color:${inc.triage_severity >= 4 ? "#fff" : "#060d18"};
          display:flex;align-items:center;justify-content:center;
          font-weight:800;font-size:12px;
          border:2px solid ${isSelected ? "#fff" : "rgba(255,255,255,0.65)"};
          box-shadow:0 0 ${isSelected ? 20 : 12}px ${color};
          cursor:pointer;
        ">S${inc.triage_severity}</div>`,
        iconSize: [isSelected ? 34 : 28, isSelected ? 34 : 28],
        iconAnchor: [isSelected ? 17 : 14, isSelected ? 17 : 14],
      });
      const marker = L.marker([inc.lat!, inc.lng!], { icon });
      marker.bindTooltip(
        `${inc.hazard_type.replace("_", " ").toUpperCase()} · ${inc.location_name || "Mumbai"} (S${inc.triage_severity})`,
      );
      marker.on("click", () => onSelect(inc.id));
      marker.addTo(group);
    }

    const selected = mappable.find((i) => i.id === selectedId);
    if (selected) {
      map.panTo([selected.lat!, selected.lng!], { animate: true });
    }
  }, [incidents, selectedId, onSelect]);

  return (
    <div
      ref={containerRef}
      className="h-full min-h-[260px] w-full overflow-hidden rounded-xl border border-slate-700/50"
    />
  );
}

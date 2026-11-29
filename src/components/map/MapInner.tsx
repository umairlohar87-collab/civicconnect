"use client";

import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { useEffect } from "react";
import { MAP_CENTER } from "@/lib/constants";

export type MapPoint = {
  id: string;
  lat: number;
  lng: number;
  title: string;
  trackingCode: string;
  status: string;
  category: string;
  overdue: boolean;
};

const STATUS_HEX: Record<string, string> = {
  SUBMITTED: "#64748b",
  UNDER_REVIEW: "#3b82f6",
  NEEDS_INFO: "#f59e0b",
  REJECTED: "#94a3b8",
  ASSIGNED: "#6366f1",
  IN_PROGRESS: "#8b5cf6",
  RESOLVED: "#14b8a6",
  CLOSED: "#10b981",
  REOPENED: "#f97316",
};

const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

export function ComplaintsMapInner({ points, height = 420 }: { points: MapPoint[]; height?: number }) {
  return (
    <MapContainer center={MAP_CENTER} zoom={11} scrollWheelZoom={false} style={{ height, width: "100%", borderRadius: 8, zIndex: 0 }}>
      <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
      {points.map((p) => (
        <CircleMarker
          key={p.id}
          center={[p.lat, p.lng]}
          radius={p.overdue ? 9 : 7}
          pathOptions={{
            color: p.overdue ? "#dc2626" : "#ffffff",
            weight: p.overdue ? 3 : 1.5,
            fillColor: STATUS_HEX[p.status] ?? "#64748b",
            fillOpacity: 0.85,
          }}
        >
          <Popup>
            <div style={{ minWidth: 180 }}>
              <strong>{p.trackingCode}</strong>
              <br />
              {p.title}
              <br />
              <span style={{ color: "#64748b" }}>
                {p.category} · {p.status.replace("_", " ").toLowerCase()}
                {p.overdue ? " · OVERDUE" : ""}
              </span>
              <br />
              <a href={`/complaints/${p.id}`}>Open complaint →</a>
            </div>
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}

function ClickHandler({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

function Recenter({ lat, lng, zoom }: { lat: number; lng: number; zoom: number }) {
  const map = useMap();
  // Primitive deps so unrelated parent re-renders don't reset the user's panning.
  useEffect(() => {
    map.setView([lat, lng], zoom);
  }, [map, lat, lng, zoom]);
  return null;
}

export function LocationPickerInner({
  value,
  center,
  onPick,
}: {
  value: { lat: number; lng: number } | null;
  center: [number, number];
  onPick: (lat: number, lng: number) => void;
}) {
  return (
    <MapContainer center={center} zoom={14} style={{ height: 280, width: "100%", borderRadius: 8, zIndex: 0 }}>
      <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
      <ClickHandler onPick={onPick} />
      <Recenter lat={value ? value.lat : center[0]} lng={value ? value.lng : center[1]} zoom={value ? 16 : 14} />
      {value && (
        <CircleMarker center={[value.lat, value.lng]} radius={10} pathOptions={{ color: "#1d4ed8", fillColor: "#3b82f6", fillOpacity: 0.7 }}>
          <Tooltip permanent direction="top">
            Complaint location
          </Tooltip>
        </CircleMarker>
      )}
    </MapContainer>
  );
}

export function SinglePointMapInner({ lat, lng }: { lat: number; lng: number }) {
  return (
    <MapContainer center={[lat, lng]} zoom={15} scrollWheelZoom={false} style={{ height: 220, width: "100%", borderRadius: 8, zIndex: 0 }}>
      <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
      <CircleMarker center={[lat, lng]} radius={10} pathOptions={{ color: "#1d4ed8", fillColor: "#3b82f6", fillOpacity: 0.7 }} />
    </MapContainer>
  );
}

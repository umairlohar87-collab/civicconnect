"use client";

// Leaflet needs `window`, so map components are loaded client-side only.
// Address text remains the core location data; maps are an optional layer.

import dynamic from "next/dynamic";

const loading = () => (
  <div className="flex h-[220px] items-center justify-center rounded-lg bg-slate-100 text-sm text-slate-500">Loading map…</div>
);

export const ComplaintsMap = dynamic(() => import("./MapInner").then((m) => m.ComplaintsMapInner), { ssr: false, loading });
export const LocationPickerMap = dynamic(() => import("./MapInner").then((m) => m.LocationPickerInner), { ssr: false, loading });
export const SinglePointMap = dynamic(() => import("./MapInner").then((m) => m.SinglePointMapInner), { ssr: false, loading });

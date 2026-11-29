"use client";

import { useMemo, useState } from "react";
import { ActionForm, Field, FieldError, SubmitButton } from "@/components/forms";
import { inputClass, labelClass } from "@/components/ui";
import { LocationPickerMap } from "@/components/map";
import { submitComplaintAction } from "@/app/actions/citizen";
import { suggestCategory, suggestPriority } from "@/lib/classifier";
import { AREAS, MAP_CENTER } from "@/lib/constants";

type Cat = { id: string; name: string; description: string | null; keywords: string; departmentName: string };

export function ComplaintForm({ categories, maxUploadMB }: { categories: Cat[]; maxUploadMB: number }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [area, setArea] = useState("");
  const [point, setPoint] = useState<{ lat: number; lng: number } | null>(null);
  const [geoError, setGeoError] = useState<string | null>(null);

  // Optional "AI-assisted" suggestion — transparent keyword rules, human confirms.
  const suggestion = useMemo(() => {
    const text = `${title} ${description}`;
    if (text.trim().length < 8) return null;
    const s = suggestCategory(text, categories);
    return s ? categories.find((c) => c.id === s.id) ?? null : null;
  }, [title, description, categories]);
  const urgency = useMemo(() => suggestPriority(`${title} ${description}`), [title, description]);

  const selected = categories.find((c) => c.id === categoryId);
  const areaCenter = AREAS.find((a) => a.name === area);
  const center: [number, number] = areaCenter ? [areaCenter.lat, areaCenter.lng] : MAP_CENTER;

  function locateMe() {
    setGeoError(null);
    if (!navigator.geolocation) return setGeoError("Your browser does not support location access.");
    navigator.geolocation.getCurrentPosition(
      (pos) => setPoint({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => setGeoError("Could not get your location. Click on the map instead."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  return (
    <ActionForm action={submitComplaintAction} className="space-y-6" resetOnSuccess={false}>
      <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-slate-900">1. What is the problem?</h2>
        <div>
          <label htmlFor="title" className={labelClass}>
            Short title <span className="text-red-600">*</span>
          </label>
          <input id="title" name="title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} placeholder="e.g. Large pothole on main road near school" className={`${inputClass} mt-1`} />
          <FieldError name="title" />
        </div>
        <div>
          <label htmlFor="description" className={labelClass}>
            Description <span className="text-red-600">*</span>
          </label>
          <textarea
            id="description"
            name="description"
            rows={5}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={2000}
            placeholder="Describe what is wrong, how long it has been happening and any safety risk."
            className={`${inputClass} mt-1`}
          />
          <p className="mt-1 text-xs text-slate-500">{description.length}/2000 · at least 15 characters</p>
          <FieldError name="description" />
        </div>

        <div>
          <label htmlFor="categoryId" className={labelClass}>
            Category <span className="text-red-600">*</span>
          </label>
          <select id="categoryId" name="categoryId" value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className={`${inputClass} mt-1`}>
            <option value="">Select a category…</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <FieldError name="categoryId" />
          {suggestion && suggestion.id !== categoryId && (
            <div className="mt-2 flex flex-wrap items-center gap-2 rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-900">
              <span>
                Suggested category: <strong>{suggestion.name}</strong>
              </span>
              <button type="button" onClick={() => setCategoryId(suggestion.id)} className="rounded bg-blue-700 px-2 py-0.5 text-xs font-medium text-white hover:bg-blue-800">
                Use this
              </button>
              <span className="text-xs text-blue-700">(suggestion only — you decide)</span>
            </div>
          )}
          {selected && (
            <p className="mt-2 text-xs text-slate-600">
              {selected.description} → routed to <strong>{selected.departmentName}</strong>.
            </p>
          )}
          {urgency && (
            <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
              Your description suggests a possible safety risk. The department will review its priority. For emergencies, contact emergency services directly.
            </p>
          )}
        </div>
      </section>

      <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-slate-900">2. Where is it?</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="area" className={labelClass}>
              Area <span className="text-red-600">*</span>
            </label>
            <select id="area" name="area" value={area} onChange={(e) => setArea(e.target.value)} className={`${inputClass} mt-1`}>
              <option value="">Select area…</option>
              {AREAS.map((a) => (
                <option key={a.name} value={a.name}>
                  {a.name}
                </option>
              ))}
            </select>
            <FieldError name="area" />
          </div>
          <Field label="Street / landmark" name="addressText" required placeholder="e.g. Block 13-D, near the main mosque" hint="A usable description is required; the map pin is optional." />
        </div>
        <div>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-slate-700">Click the map to pin the exact spot (optional).</p>
            <div className="flex gap-2">
              <button type="button" onClick={locateMe} className="rounded-md px-2.5 py-1 text-xs font-medium text-blue-700 ring-1 ring-blue-200 hover:bg-blue-50">
                Use my location
              </button>
              {point && (
                <button type="button" onClick={() => setPoint(null)} className="rounded-md px-2.5 py-1 text-xs font-medium text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
                  Clear pin
                </button>
              )}
            </div>
          </div>
          <LocationPickerMap value={point} center={center} onPick={(lat, lng) => setPoint({ lat, lng })} />
          {geoError && <p className="mt-1 text-xs text-amber-700">{geoError}</p>}
          {point && (
            <p className="mt-1 font-mono text-xs text-slate-500">
              {point.lat.toFixed(5)}, {point.lng.toFixed(5)}
            </p>
          )}
          <input type="hidden" name="latitude" value={point?.lat ?? ""} />
          <input type="hidden" name="longitude" value={point?.lng ?? ""} />
        </div>
      </section>

      <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-slate-900">3. Photos (optional)</h2>
        <Field
          label="Attach up to 3 photos"
          name="photos"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          hint={`JPEG, PNG or WebP, max ${maxUploadMB} MB each. Avoid photographing people's faces or vehicle number plates.`}
        />
      </section>

      <div className="flex items-center justify-between gap-4">
        <p className="text-xs text-slate-500">Your name and contact details are only visible to staff handling this complaint.</p>
        <SubmitButton>Submit complaint</SubmitButton>
      </div>
    </ActionForm>
  );
}

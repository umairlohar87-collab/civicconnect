"use client";

// Minimal global toast. Success messages are shown here (not inside the
// form) because a successful workflow action often removes the panel that
// triggered it — e.g. "Start review" disappears once the review has started.

import { useEffect, useState } from "react";

const EVENT = "cc-toast";

export function toast(message: string) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: message }));
}

export function Toaster() {
  const [items, setItems] = useState<{ id: number; message: string }[]>([]);
  useEffect(() => {
    let n = 0;
    const onToast = (e: Event) => {
      const id = ++n;
      setItems((list) => [...list, { id, message: (e as CustomEvent<string>).detail }]);
      setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), 5000);
    };
    window.addEventListener(EVENT, onToast);
    return () => window.removeEventListener(EVENT, onToast);
  }, []);
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-4 right-4 z-[1000] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2">
      {items.map((t) => (
        <div key={t.id} role="status" className="pointer-events-auto rounded-md border border-emerald-200 bg-white px-4 py-3 text-sm text-emerald-900 shadow-lg">
          <span className="mr-2 font-bold text-emerald-600">✓</span>
          {t.message}
        </div>
      ))}
    </div>
  );
}

"use client";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="mx-auto max-w-lg px-4 py-24 text-center">
      <h1 className="text-2xl font-bold text-[#1b3149]">Something went wrong</h1>
      <p className="mt-2 text-sm text-slate-600">The error has been logged{error.digest ? ` (ref ${error.digest})` : ""}. Please try again.</p>
      <button onClick={reset} className="mt-6 rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800">
        Try again
      </button>
    </div>
  );
}

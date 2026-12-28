import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { ContributorTerms } from "./ContributorTerms";
import { ProgramStatus, TELEMETRY_SUMMARY, TelemetryStatus } from "./types";

/** Asked once, after install. Nothing is preselected and "no" costs nothing. */
export function FirstRun({ onDone }: { onDone: () => void }) {
  const [program, setProgram] = useState<ProgramStatus | null>(null);
  const [needed, setNeeded] = useState(false);
  const [usage, setUsage] = useState(false);
  const [join, setJoin] = useState(false);
  const [adult, setAdult] = useState(false);
  const [credit, setCredit] = useState("");
  const [error, setError] = useState("");

  const [loadFailed, setLoadFailed] = useState(false);

  const load = useCallback(() => {
    setLoadFailed(false);
    Promise.all([
      api.get<ProgramStatus>("/privacy/program"),
      api.get<TelemetryStatus>("/privacy/telemetry"),
    ])
      .then(([p, t]) => {
        setProgram(p);
        setNeeded(!p.answered || !t.asked);
      })
      .catch(() => setLoadFailed(true));
  }, []);

  useEffect(load, [load]);

  if (loadFailed) {
    return (
      <div role="alert" className="card fixed bottom-4 right-4 z-[60] flex items-center gap-2 text-xs">
        <span className="text-stone-300">Could not load the privacy choices.</span>
        <button className="btn-secondary" onClick={load}>
          Try again
        </button>
      </div>
    );
  }
  if (!needed || !program) return null;

  const save = async () => {
    setError("");
    try {
      await api.put("/privacy/telemetry", { enabled: usage });
      await api.put("/privacy/program", { join, adult, credit_name: credit });
      setNeeded(false);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save your choice.");
    }
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="first-run-title"
        className="max-h-full w-full max-w-lg space-y-4 overflow-y-auto rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl"
      >
        <h2 id="first-run-title" className="text-lg font-semibold text-stone-100">
          Two optional choices
        </h2>
        <p className="text-xs text-stone-400">
          Nothing is ticked for you. Tolstoy works the same if you leave both off, and you can
          change your mind in AI &amp; Settings.
        </p>

        <label className="flex gap-2 text-sm text-stone-200">
          <input type="checkbox" checked={usage} onChange={(e) => setUsage(e.target.checked)} />
          <span>
            Share anonymous usage events
            <span className="block text-xs text-stone-400">{TELEMETRY_SUMMARY}</span>
          </span>
        </label>

        <label className="flex gap-2 text-sm text-stone-200">
          <input type="checkbox" checked={join} onChange={(e) => setJoin(e.target.checked)} />
          <span>
            Contribute my writing to train a writing model
            <span className="block text-xs text-stone-400">
              Models trained on your writing may be sold. You own your stories.
            </span>
          </span>
        </label>

        {join && (
          <div className="space-y-2">
            <ContributorTerms program={program} />
            <label className="flex gap-2 text-xs text-stone-200">
              <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
              <span>I am 18 or older and I agree to the statement above</span>
            </label>
            <input
              className="input text-xs"
              placeholder="Name for credit (optional)"
              value={credit}
              onChange={(e) => setCredit(e.target.value)}
            />
          </div>
        )}

        {error && <p className="text-xs text-red-300">{error}</p>}
        <div className="flex justify-end">
          <button className="btn-primary" onClick={save} disabled={join && !adult}>
            Continue
          </button>
        </div>
      </div>
    </div>
  );
}

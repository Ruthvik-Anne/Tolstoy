import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { NovelSummary } from "../../lib/types";
import { ContributorTerms } from "./ContributorTerms";
import { ProgramStatus, TELEMETRY_SUMMARY, TelemetryStatus, TrainingStatus } from "./types";

export function PrivacyPanel() {
  const [telemetry, setTelemetry] = useState<TelemetryStatus | null>(null);
  const [program, setProgram] = useState<ProgramStatus | null>(null);
  const [events, setEvents] = useState<string | null>(null);
  const [adult, setAdult] = useState(false);
  const [credit, setCredit] = useState("");
  const [novels, setNovels] = useState<NovelSummary[]>([]);
  const [novelId, setNovelId] = useState("");
  const [training, setTraining] = useState<TrainingStatus | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const [t, p, n] = await Promise.all([
      api.get<TelemetryStatus>("/privacy/telemetry"),
      api.get<ProgramStatus>("/privacy/program"),
      api.get<NovelSummary[]>("/novels"),
    ]);
    setTelemetry(t);
    setProgram(p);
    setCredit(p.credit_name);
    setNovels(n.filter((x) => x.id !== "nvl_sample01"));
  }, []);

  useEffect(() => {
    load().catch((e) => setError(String(e)));
  }, [load]);

  useEffect(() => {
    setTraining(null);
    if (novelId) api.get<TrainingStatus>(`/privacy/training/${novelId}`).then(setTraining);
  }, [novelId, program?.joined]);

  if (!telemetry || !program) return null;

  const act = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work.");
    }
  };
  const path = `/privacy/training/${novelId}`;

  return (
    <section className="card space-y-4 text-xs text-stone-300">
      <h2 className="text-sm font-bold text-stone-100">Privacy &amp; data</h2>
      {error && <p className="text-red-300">{error}</p>}

      <div className="space-y-2">
        <label className="flex gap-2">
          <input
            type="checkbox"
            checked={telemetry.enabled}
            disabled={telemetry.hard_disabled}
            onChange={(e) =>
              act(() => api.put("/privacy/telemetry", { enabled: e.target.checked }))
            }
          />
          <span>
            Share anonymous usage events
            <span className="block text-stone-400">{TELEMETRY_SUMMARY}</span>
          </span>
        </label>
        <p className="text-stone-500">
          {telemetry.endpoint
            ? `Sent to ${telemetry.endpoint}`
            : "No receiver is configured, so events stay on this computer."}
        </p>
        {telemetry.needs_reconsent && (
          <button
            className="btn-secondary"
            onClick={() => act(() => api.put("/privacy/telemetry", { enabled: true }))}
          >
            The receiver changed. Agree to the new address
          </button>
        )}
        <div className="flex gap-2">
          <button
            className="btn-secondary"
            onClick={async () =>
              setEvents(JSON.stringify(await api.get("/privacy/telemetry/log"), null, 1))
            }
          >
            Show recorded events
          </button>
          <button
            className="btn-secondary"
            onClick={() => act(() => api.delete("/privacy/telemetry/log")).then(() => setEvents(null))}
          >
            Delete the log
          </button>
        </div>
        {events !== null && (
          <pre className="max-h-48 overflow-auto rounded bg-stone-950 p-2 text-[10px]">{events}</pre>
        )}
      </div>

      <div className="space-y-2 border-t border-stone-800 pt-3">
        <h3 className="font-semibold text-stone-200">Contribute writing to train a model</h3>
        <ContributorTerms program={program} />
        {program.joined ? (
          <>
            <p>
              Your contributor code: <span className="font-mono">{program.contributor_code}</span>
            </p>
            <button
              className="btn-secondary"
              onClick={() => act(() => api.put("/privacy/program", { join: false }))}
            >
              Stop contributing
            </button>
          </>
        ) : (
          <>
            <label className="flex gap-2">
              <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
              <span>I am 18 or older and I agree to the statement above</span>
            </label>
            <input
              className="input text-xs"
              placeholder="Name for credit (optional)"
              value={credit}
              onChange={(e) => setCredit(e.target.value)}
            />
            <button
              className="btn-primary"
              disabled={!adult}
              onClick={() =>
                act(() => api.put("/privacy/program", { join: true, adult, credit_name: credit }))
              }
            >
              Join
            </button>
          </>
        )}

        <select className="input text-xs" value={novelId} onChange={(e) => setNovelId(e.target.value)}>
          <option value="">Choose a novel to see its records</option>
          {novels.map((n) => (
            <option key={n.id} value={n.id}>
              {n.metadata.title}
            </option>
          ))}
        </select>

        {training && training.novel_id === novelId && (
          <div className="space-y-2">
            <p>
              {training.enabled ? `Included since ${training.granted_on}.` : "Not included."}{" "}
              {training.records.length} record(s) saved.
            </p>
            {training.paused && (
              <p className="text-amber-300">
                Collection is paused because a model reply could not be checked. To resume, press
                Stop for this novel, then Include this novel. Every other novel has to be included
                again too.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              {training.enabled ? (
                <button
                  className="btn-secondary"
                  onClick={async () => setTraining(await api.delete<TrainingStatus>(path))}
                >
                  Stop for this novel
                </button>
              ) : (
                program.joined && (
                  <button
                    className="btn-primary"
                    onClick={async () =>
                      setTraining(await api.post<TrainingStatus>(path, { agree: true }))
                    }
                  >
                    Include this novel
                  </button>
                )
              )}
              {training.enabled && (
                <a className="btn-secondary" href={`/api${path}/export`}>
                  Export file
                </a>
              )}
              <button
                className="btn-secondary"
                onClick={async () =>
                  setTraining(await api.delete<TrainingStatus>(`${path}?erase=true`))
                }
              >
                Stop and delete records
              </button>
            </div>
            <ul className="max-h-60 space-y-1 overflow-y-auto">
              {training.records.map((r) => (
                <li key={r.id} className="flex gap-2 border-t border-stone-800 pt-1">
                  <span className="flex-1">
                    {r.after ?? r.text}
                    {!r.exported && <em className="ml-1 text-stone-500">(not in the export file)</em>}
                  </span>
                  <button
                    className="btn-ghost text-[10px]"
                    onClick={async () =>
                      setTraining(await api.delete<TrainingStatus>(`${path}/records/${r.id}`))
                    }
                  >
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

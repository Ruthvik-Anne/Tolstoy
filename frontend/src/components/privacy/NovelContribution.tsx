import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { ProgramStatus, TrainingStatus } from "./types";

const dismissKey = (id: string) => `tolstoy_skip_contribution_${id}`;

/** Contributors still choose novel by novel. */
export function NovelContribution({
  novelId,
  title,
  version,
}: {
  novelId: string;
  title: string;
  version: number;
}) {
  // Holding the novel's id, not a flag, means a late reply cannot show under another novel.
  const [showFor, setShowFor] = useState("");

  const refresh = useCallback(async () => {
    setShowFor("");
    if (novelId === "nvl_sample01" || localStorage.getItem(dismissKey(novelId))) return;
    const program = await api.get<ProgramStatus>("/privacy/program");
    if (!program.joined) return;
    const status = await api.get<TrainingStatus>(`/privacy/training/${novelId}`);
    if (!status.enabled) setShowFor(novelId);
  }, [novelId]);

  useEffect(() => {
    refresh().catch(() => setShowFor(""));
  }, [refresh, version]);

  if (showFor !== novelId) return null;

  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-stone-700 bg-stone-900 px-3 py-2 text-xs text-stone-300">
      <span className="flex-1">
        Include &ldquo;{title}&rdquo; in your writing contribution? Only what you write or rewrite
        from now on is saved.
      </span>
      <button
        className="btn-primary text-[11px]"
        onClick={async () => {
          await api.post(`/privacy/training/${novelId}`, { agree: true });
          setShowFor("");
        }}
      >
        Include
      </button>
      <button
        className="btn-secondary text-[11px]"
        onClick={() => {
          localStorage.setItem(dismissKey(novelId), "1");
          setShowFor("");
        }}
      >
        Not this one
      </button>
    </div>
  );
}

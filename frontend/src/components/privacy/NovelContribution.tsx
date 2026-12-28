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
  const [show, setShow] = useState(false);

  const refresh = useCallback(async () => {
    setShow(false);
    if (novelId === "nvl_sample01" || localStorage.getItem(dismissKey(novelId))) return;
    const program = await api.get<ProgramStatus>("/privacy/program");
    if (!program.joined) return;
    const status = await api.get<TrainingStatus>(`/privacy/training/${novelId}`);
    setShow(!status.enabled);
  }, [novelId]);

  useEffect(() => {
    refresh().catch(() => setShow(false));
  }, [refresh, version]);

  if (!show) return null;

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
          setShow(false);
        }}
      >
        Include
      </button>
      <button
        className="btn-secondary text-[11px]"
        onClick={() => {
          localStorage.setItem(dismissKey(novelId), "1");
          setShow(false);
        }}
      >
        Not this one
      </button>
    </div>
  );
}

import { useState } from "react";
import { CheckCircle2, Database, RefreshCw } from "lucide-react";
import { api } from "../../lib/api";
import { Character } from "../../lib/types";

interface ProposedDelta {
  character_id?: string;
  summary?: string;
  rank_change?: string | null;
  rank_numeric_delta?: number;
  skills_unlocked?: string[];
  status_change?: string | null;
  resource_deltas?: Record<string, number>;
  fatigue_delta?: number;
}

interface ProposedFact {
  character_id?: string;
  fact?: string;
  keywords?: string[];
  truth_status?: string;
}

interface Props {
  novelId: string;
  chapterId: string;
  prose: string;
  characters: Character[];
  onApplied: () => Promise<void>;
  onStatus: (msg: string) => void;
}

export function StateExtractorPanel({
  novelId,
  chapterId,
  prose,
  characters,
  onApplied,
  onStatus,
}: Props) {
  const [busy, setBusy] = useState<"extract" | "apply" | null>(null);
  const [deltas, setDeltas] = useState<ProposedDelta[]>([]);
  const [facts, setFacts] = useState<ProposedFact[]>([]);
  const [selectedDeltas, setSelectedDeltas] = useState<Set<number>>(new Set());
  const [selectedFacts, setSelectedFacts] = useState<Set<number>>(new Set());
  const [timelineNote, setTimelineNote] = useState("");
  const [applySummary, setApplySummary] = useState("");

  const charName = (cid?: string) =>
    characters.find((c) => c.id === cid)?.name || cid || "Unknown";

  const extract = async () => {
    setBusy("extract");
    setApplySummary("");
    try {
      const res = await api.post<{
        proposed: {
          deltas?: ProposedDelta[];
          new_facts?: ProposedFact[];
          timeline_note?: string;
        };
        cost_usd: number;
      }>(`/novels/${novelId}/ai/state-extract/${chapterId}`);
      const d = res.proposed.deltas || [];
      const f = res.proposed.new_facts || [];
      setDeltas(d);
      setFacts(f);
      setSelectedDeltas(new Set(d.map((_, i) => i)));
      setSelectedFacts(new Set(f.map((_, i) => i)));
      setTimelineNote(res.proposed.timeline_note || "");
      onStatus(
        `Extracted ${d.length} delta(s) and ${f.length} fact(s) ($${res.cost_usd.toFixed(4)}).`
      );
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "State extraction failed.");
    } finally {
      setBusy(null);
    }
  };

  const apply = async () => {
    const chosenDeltas = deltas.filter((_, i) => selectedDeltas.has(i));
    const chosenFacts = facts.filter((_, i) => selectedFacts.has(i));
    if (chosenDeltas.length === 0 && chosenFacts.length === 0) return;
    setBusy("apply");
    try {
      const res = await api.post<{
        ok: boolean;
        added_deltas: number;
        added_facts: number;
        regression_status: string;
      }>(`/novels/${novelId}/ai/state-apply/${chapterId}`, {
        deltas: chosenDeltas,
        new_facts: chosenFacts,
      });
      setApplySummary(
        `Applied +${res.added_deltas} delta(s), +${res.added_facts} fact(s). Regression: ${res.regression_status}.`
      );
      setDeltas([]);
      setFacts([]);
      setSelectedDeltas(new Set());
      setSelectedFacts(new Set());
      await onApplied();
      onStatus(
        `Applied canon updates (+${res.added_deltas}d, +${res.added_facts}f) · ${res.regression_status}.`
      );
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Failed to apply state deltas.");
    } finally {
      setBusy(null);
    }
  };

  const toggleIndex = (set: Set<number>, idx: number, setter: (s: Set<number>) => void) => {
    const next = new Set(set);
    if (next.has(idx)) next.delete(idx);
    else next.add(idx);
    setter(next);
  };

  const totalSelected = selectedDeltas.size + selectedFacts.size;

  return (
    <div className="space-y-2.5 text-xs">
      <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
        <div className="flex items-center gap-1.5 font-semibold text-stone-200">
          <Database className="h-3.5 w-3.5 text-amber-400" />
          Dynamic State Updater
        </div>
        <p className="text-[11px] text-stone-400">
          Extract rank changes, unlocked skills, status updates, and newly learned secrets after drafting or approving a chapter.
        </p>
        <button
          type="button"
          className="btn-primary w-full justify-center text-[11px]"
          disabled={busy !== null || !prose.trim()}
          onClick={extract}
        >
          {busy === "extract" ? (
            <RefreshCw className="h-3 w-3 animate-spin" />
          ) : (
            <Database className="h-3 w-3" />
          )}
          {busy === "extract" ? "Extracting..." : "Extract State from Chapter"}
        </button>
      </div>

      {applySummary && (
        <div className="flex items-start gap-1.5 rounded-lg border border-emerald-800/40 bg-emerald-950/30 p-2.5 text-[11px] text-emerald-300">
          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{applySummary}</span>
        </div>
      )}

      {timelineNote && (
        <div className="rounded-lg border border-stone-800 bg-stone-950 p-2.5 text-[11px] text-stone-300">
          <strong className="text-amber-400">Timeline note: </strong>
          {timelineNote}
        </div>
      )}

      {deltas.length > 0 && (
        <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
          <div className="font-semibold text-stone-200">Proposed Progress Deltas ({deltas.length})</div>
          {deltas.map((d, i) => (
            <label
              key={i}
              className="flex cursor-pointer items-start gap-2 rounded bg-stone-900/70 p-2 text-[11px]"
            >
              <input
                type="checkbox"
                checked={selectedDeltas.has(i)}
                onChange={() => toggleIndex(selectedDeltas, i, setSelectedDeltas)}
              />
              <div className="min-w-0">
                <div className="font-semibold text-stone-100">{charName(d.character_id)}</div>
                <div className="text-stone-300">{d.summary || "State delta"}</div>
                <div className="mt-0.5 flex flex-wrap gap-1">
                  {d.rank_change && (
                    <span className="badge bg-emerald-950 text-emerald-300">Rank → {d.rank_change}</span>
                  )}
                  {d.status_change && (
                    <span className="badge bg-red-950 text-red-300">Status → {d.status_change}</span>
                  )}
                  {(d.skills_unlocked || []).map((s) => (
                    <span key={s} className="badge bg-blue-950 text-blue-300">+{s}</span>
                  ))}
                </div>
              </div>
            </label>
          ))}
        </div>
      )}

      {facts.length > 0 && (
        <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
          <div className="font-semibold text-stone-200">Proposed Knowledge Facts ({facts.length})</div>
          {facts.map((f, i) => (
            <label
              key={i}
              className="flex cursor-pointer items-start gap-2 rounded bg-stone-900/70 p-2 text-[11px]"
            >
              <input
                type="checkbox"
                checked={selectedFacts.has(i)}
                onChange={() => toggleIndex(selectedFacts, i, setSelectedFacts)}
              />
              <div className="min-w-0">
                <div className="font-semibold text-stone-100">
                  {charName(f.character_id)}{" "}
                  <span className="badge bg-stone-800 text-amber-400">{f.truth_status || "true"}</span>
                </div>
                <div className="text-stone-300">{f.fact}</div>
                {f.keywords && f.keywords.length > 0 && (
                  <div className="text-[10px] text-stone-500">Keywords: {f.keywords.join(", ")}</div>
                )}
              </div>
            </label>
          ))}
        </div>
      )}

      {(deltas.length > 0 || facts.length > 0) && (
        <button
          type="button"
          className="btn-primary w-full justify-center text-[11px]"
          disabled={busy !== null || totalSelected === 0}
          onClick={apply}
        >
          {busy === "apply" ? "Applying..." : `Apply Selected to Canon (${totalSelected})`}
        </button>
      )}
    </div>
  );
}

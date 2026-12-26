import { useState } from "react";
import { Check, Pin, RefreshCw, Sparkles, X } from "lucide-react";
import { api } from "../../lib/api";
import { ReviewPin } from "../../lib/types";

interface Props {
  novelId: string;
  chapterId: string;
  pins: ReviewPin[];
  selectedText: string;
  onClearSelection: () => void;
  onPinsChange: (pins: ReviewPin[]) => void;
  onProseAccepted: (prose: string, wordCount: number) => void;
  onStatus: (msg: string) => void;
}

export function PinsPanel({
  novelId,
  chapterId,
  pins,
  selectedText,
  onClearSelection,
  onPinsChange,
  onProseAccepted,
  onStatus,
}: Props) {
  const [excerpt, setExcerpt] = useState("");
  const [instruction, setInstruction] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const effectiveExcerpt = excerpt || selectedText;

  const createPin = async () => {
    const sel = effectiveExcerpt.trim();
    const inst = instruction.trim();
    if (!sel || !inst) return;
    setBusyId("new");
    try {
      const pin = await api.post<ReviewPin>(`/novels/${novelId}/chapters/${chapterId}/pins`, {
        selected_text: sel,
        instruction: inst,
      });
      onPinsChange([pin, ...pins]);
      setExcerpt("");
      setInstruction("");
      onClearSelection();
      onStatus("Fix pin added.");
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Failed to add pin.");
    } finally {
      setBusyId(null);
    }
  };

  const patchPin = async (pinId: string) => {
    setBusyId(pinId);
    try {
      const res = await api.post<{ pin: ReviewPin; cost_usd: number }>(
        `/novels/${novelId}/ai/patch/${chapterId}/${pinId}`
      );
      onPinsChange(pins.map((p) => (p.id === pinId ? res.pin : p)));
      onStatus(`Delta patch ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Delta patch failed.");
    } finally {
      setBusyId(null);
    }
  };

  const acceptPin = async (pinId: string) => {
    setBusyId(pinId);
    try {
      const res = await api.post<{ ok: boolean; prose: string; word_count: number }>(
        `/novels/${novelId}/chapters/${chapterId}/pins/${pinId}/accept`
      );
      onPinsChange(pins.map((p) => (p.id === pinId ? { ...p, status: "accepted" } : p)));
      onProseAccepted(res.prose, res.word_count);
      onStatus("Patch accepted, DPO pair saved & Feedback Memory updated.");
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Failed to accept pin.");
    } finally {
      setBusyId(null);
    }
  };

  const rejectPin = async (pinId: string) => {
    setBusyId(pinId);
    try {
      const res = await api.post<{ ok: boolean; pin: ReviewPin }>(
        `/novels/${novelId}/chapters/${chapterId}/pins/${pinId}/reject`
      );
      onPinsChange(pins.map((p) => (p.id === pinId ? res.pin : p)));
      onStatus("Pin dismissed.");
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Failed to reject pin.");
    } finally {
      setBusyId(null);
    }
  };

  const statusStyle: Record<ReviewPin["status"], string> = {
    open: "bg-stone-800 text-stone-300",
    patched: "bg-amber-600/20 text-amber-400",
    accepted: "bg-emerald-950 text-emerald-300",
    rejected: "bg-stone-800/60 text-stone-500",
  };

  return (
    <div className="space-y-3 text-xs">
      {/* Add Pin Composer */}
      <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
        <div className="flex items-center gap-1.5 font-semibold text-stone-200">
          <Pin className="h-3.5 w-3.5 text-amber-400" />
          New Fix Pin (Pin → Patch → Learn)
        </div>
        <textarea
          rows={2}
          className="input resize-none text-[11px]"
          placeholder="Highlight text in the editor (or paste excerpt here)..."
          value={effectiveExcerpt}
          onChange={(e) => setExcerpt(e.target.value)}
        />
        <input
          className="input text-[11px]"
          placeholder="Fix instruction (e.g. 'Cut filter words, sharpen tension')"
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && createPin()}
        />
        <div className="flex items-center justify-between gap-2">
          {selectedText && !excerpt && (
            <span className="truncate text-[10px] text-amber-400">Using editor selection</span>
          )}
          <button
            type="button"
            className="btn-primary ml-auto text-[11px]"
            disabled={busyId === "new" || !effectiveExcerpt.trim() || !instruction.trim()}
            onClick={createPin}
          >
            <Pin className="h-3 w-3" /> Add Pin
          </button>
        </div>
      </div>

      {/* Pin List */}
      {pins.length === 0 && (
        <p className="text-[11px] text-stone-500">
          No fix pins yet. Highlight any line in the manuscript to pin a targeted AI revision and train your voice memory.
        </p>
      )}
      <div className="space-y-2">
        {[...pins].reverse().map((pin) => {
          const isBusy = busyId === pin.id;
          return (
            <div
              key={pin.id}
              className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className={`badge ${statusStyle[pin.status]}`}>{pin.status}</span>
                {pin.status !== "accepted" && pin.status !== "rejected" && (
                  <button
                    type="button"
                    aria-label="Reject pin"
                    className="text-stone-500 hover:text-red-400"
                    disabled={isBusy}
                    onClick={() => rejectPin(pin.id)}
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              <div className="font-medium text-stone-200">{pin.instruction}</div>

              {pin.status === "open" && (
                <>
                  <blockquote className="border-l-2 border-stone-700 pl-2 font-serif text-[11px] italic text-stone-400">
                    {pin.selected_text}
                  </blockquote>
                  <button
                    type="button"
                    className="btn-primary w-full justify-center text-[11px]"
                    disabled={isBusy}
                    onClick={() => patchPin(pin.id)}
                  >
                    {isBusy ? (
                      <RefreshCw className="h-3 w-3 animate-spin" />
                    ) : (
                      <Sparkles className="h-3 w-3" />
                    )}
                    {isBusy ? "Patching..." : "Patch with AI"}
                  </button>
                </>
              )}

              {pin.status === "patched" && (
                <>
                  <div className="space-y-1.5 font-serif text-[11px]">
                    <div className="rounded bg-red-950/40 px-2 py-1 text-red-200 line-through">
                      {pin.before_patch || pin.selected_text}
                    </div>
                    <div className="rounded bg-emerald-950/40 px-2 py-1 text-emerald-200">
                      {pin.after_patch}
                    </div>
                  </div>
                  {pin.learned_rule && (
                    <div className="rounded bg-amber-950/30 px-2 py-1 text-[10px] text-amber-200">
                      <strong>Learned rule:</strong> {pin.learned_rule}
                    </div>
                  )}
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      className="btn-primary flex-1 justify-center text-[11px]"
                      disabled={isBusy}
                      onClick={() => acceptPin(pin.id)}
                    >
                      <Check className="h-3 w-3" /> Accept &amp; Learn
                    </button>
                    <button
                      type="button"
                      className="btn-secondary text-[11px]"
                      disabled={isBusy}
                      onClick={() => patchPin(pin.id)}
                    >
                      Retry
                    </button>
                  </div>
                </>
              )}

              {pin.status === "accepted" && (
                <div className="space-y-1 text-[10px] text-emerald-300">
                  <div>Applied &amp; logged to DPO dataset.</div>
                  {pin.learned_rule && (
                    <div className="text-amber-200">Rule learned: {pin.learned_rule}</div>
                  )}
                </div>
              )}

              {pin.status === "rejected" && (
                <div className="text-[10px] text-stone-500 line-through">{pin.selected_text}</div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

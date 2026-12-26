import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Coins, Eye, EyeOff, Pin, RefreshCw } from "lucide-react";
import { api } from "../../lib/api";
import { ContextPacket } from "../../lib/types";

interface CostEstimate {
  role: string;
  provider_id: string;
  model: string;
  input_tokens: number;
  cached_tokens: number;
  estimated_output_tokens: number;
  estimated_cost_usd: number;
  estimated_savings_usd: number;
  within_caps: boolean;
  cap_warning: string;
}

interface Props {
  novelId: string;
  chapterId: string;
  tokenBudget: number;
  onTokenBudgetChange: (budget: number) => void;
  contextPacket: ContextPacket | null;
  onContextUpdated: (packet: ContextPacket) => void;
}

export function ContextInspectorPanel({
  novelId,
  chapterId,
  tokenBudget,
  onTokenBudgetChange,
  contextPacket,
  onContextUpdated,
}: Props) {
  const [excludedIds, setExcludedIds] = useState<string[]>([]);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const [estimate, setEstimate] = useState<CostEstimate | null>(null);
  const [loading, setLoading] = useState(false);

  const refreshContext = useCallback(
    async (budget: number, exclude: string[], pin: string[]) => {
      setLoading(true);
      try {
        const params = new URLSearchParams({ budget: String(budget) });
        if (exclude.length) params.set("exclude", exclude.join(","));
        if (pin.length) params.set("pin", pin.join(","));
        const [ctx, est] = await Promise.all([
          api.get<ContextPacket>(`/novels/${novelId}/engines/context/${chapterId}?${params.toString()}`),
          api.get<CostEstimate>(`/novels/${novelId}/ai/estimate/${chapterId}?role=writer&budget=${budget}`),
        ]);
        onContextUpdated(ctx);
        setEstimate(est);
      } finally {
        setLoading(false);
      }
    },
    [novelId, chapterId, onContextUpdated]
  );

  useEffect(() => {
    refreshContext(tokenBudget, excludedIds, pinnedIds).catch(() => {});
  }, [novelId, chapterId, tokenBudget, excludedIds, pinnedIds, refreshContext]);

  const toggleExclude = (source: string) => {
    setExcludedIds((prev) =>
      prev.includes(source) ? prev.filter((x) => x !== source) : [...prev, source]
    );
    setPinnedIds((prev) => prev.filter((x) => x !== source));
  };

  const togglePin = (source: string) => {
    setPinnedIds((prev) =>
      prev.includes(source) ? prev.filter((x) => x !== source) : [...prev, source]
    );
    setExcludedIds((prev) => prev.filter((x) => x !== source));
  };

  return (
    <div className="space-y-2.5 text-xs">
      {/* Pre-Run Cost Estimate */}
      {estimate && (
        <div
          className={`space-y-1 rounded-lg border p-2.5 text-[11px] ${
            estimate.within_caps
              ? "border-stone-800 bg-stone-950"
              : "border-red-900/60 bg-red-950/30"
          }`}
        >
          <div className="flex items-center justify-between font-semibold text-stone-200">
            <span className="flex items-center gap-1.5">
              <Coins className="h-3.5 w-3.5 text-amber-400" /> Cost Preview (Writer)
            </span>
            <span className="font-mono text-amber-400">
              ${estimate.estimated_cost_usd.toFixed(4)}
            </span>
          </div>
          <div className="text-[10px] text-stone-400">
            {estimate.provider_id} / <span className="font-mono">{estimate.model}</span>
          </div>
          <div className="flex items-center justify-between text-[10px] text-stone-400">
            <span>
              In: {estimate.input_tokens} tok ({estimate.cached_tokens} cached)
            </span>
            {estimate.estimated_savings_usd > 0 && (
              <span className="text-emerald-400">
                Save ${estimate.estimated_savings_usd.toFixed(4)}
              </span>
            )}
          </div>
          {!estimate.within_caps && estimate.cap_warning && (
            <div className="mt-1 flex items-start gap-1 text-[10px] text-red-200">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
              <span>{estimate.cap_warning}</span>
            </div>
          )}
        </div>
      )}

      {/* Token Budget Slider */}
      <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="font-semibold text-stone-200">Context Inspector</span>
          <button
            type="button"
            aria-label="Refresh context"
            className="text-stone-400 hover:text-stone-100"
            onClick={() => refreshContext(tokenBudget, excludedIds, pinnedIds)}
          >
            <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
        <div className="flex items-center justify-between text-[10px] text-stone-400">
          <span>
            {contextPacket?.total_tokens ?? 0} / {tokenBudget} tok ({contextPacket?.cacheable_tokens ?? 0} cached)
          </span>
          {contextPacket?.cacheable_prefix_hash && (
            <span className="font-mono">#{contextPacket.cacheable_prefix_hash.slice(0, 6)}</span>
          )}
        </div>
        <input
          type="range"
          min={1500}
          max={16000}
          step={500}
          value={tokenBudget}
          onChange={(e) => onTokenBudgetChange(Number(e.target.value))}
          className="w-full accent-amber-500"
          aria-label="Context token budget"
        />

        {excludedIds.length > 0 && (
          <div className="space-y-1 border-t border-stone-800 pt-2">
            <div className="text-[10px] text-stone-500">Excluded (click to restore):</div>
            <div className="flex flex-wrap gap-1">
              {excludedIds.map((src) => (
                <button
                  key={src}
                  type="button"
                  onClick={() => toggleExclude(src)}
                  className="badge cursor-pointer bg-stone-800 text-stone-400 line-through hover:text-stone-100"
                >
                  {src}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="max-h-56 space-y-1 overflow-y-auto pt-1">
          {(contextPacket?.items || []).map((item) => {
            const isPinned = pinnedIds.includes(item.source);
            const canToggle = !item.cacheable && item.source !== "style_sheet";
            return (
              <div
                key={item.source}
                className={`rounded border px-2 py-1.5 text-[10px] ${
                  item.included
                    ? "border-stone-800 bg-stone-900/70"
                    : "border-stone-800/50 bg-stone-950 opacity-50"
                }`}
              >
                <div className="flex items-start justify-between gap-1.5">
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-stone-200">{item.title}</div>
                    <div className="text-stone-500">
                      {item.tokens} tok · {item.tier}
                      {item.cacheable ? " · cached" : ""} · {item.reason}
                    </div>
                  </div>
                  {canToggle && (
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        title={isPinned ? "Unpin" : "Pin as must-have"}
                        onClick={() => togglePin(item.source)}
                        className={`p-0.5 ${isPinned ? "text-amber-400" : "text-stone-500 hover:text-stone-200"}`}
                      >
                        <Pin className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title="Exclude from context"
                        onClick={() => toggleExclude(item.source)}
                        className="p-0.5 text-stone-500 hover:text-red-400"
                      >
                        {item.included ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

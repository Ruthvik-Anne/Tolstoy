import { useCallback, useEffect, useState } from "react";
import {
  Save,
  Sparkles,
  Wrench,
  Eye,
  Pin,
  History,
  Check,
  AlertTriangle,
  Wand2,
  ShieldAlert,
  RotateCcw,
} from "lucide-react";
import { api } from "../lib/api";
import {
  AiTellResult,
  ChapterCard,
  ChapterSnapshot,
  ContextPacket,
  RegressionIssue,
  ReviewPin,
} from "../lib/types";

interface Props {
  novelId: string;
  chapterId: string;
  onChapterSaved: () => void;
}

export function ReviewStudio({ novelId, chapterId, onChapterSaved }: Props) {
  const [chapter, setChapter] = useState<ChapterCard | null>(null);
  const [prose, setProse] = useState("");
  const [snapshots, setSnapshots] = useState<ChapterSnapshot[]>([]);
  const [pins, setPins] = useState<ReviewPin[]>([]);
  const [aiTells, setAiTells] = useState<AiTellResult | null>(null);
  const [regIssues, setRegIssues] = useState<RegressionIssue[]>([]);
  const [contextPacket, setContextPacket] = useState<ContextPacket | null>(null);
  const [rightTab, setRightTab] = useState<"lint" | "context" | "pins" | "ai" | "snaps">("lint");
  const [statusMsg, setStatusMsg] = useState("");
  const [busy, setBusy] = useState(false);

  // Pin form
  const [pinSelected, setPinSelected] = useState("");
  const [pinInstruction, setPinInstruction] = useState("");

  // AI extras
  const [extraDir, setExtraDir] = useState("");
  const [aiOutput, setAiOutput] = useState("");
  const [costPreview, setCostPreview] = useState<{
    model: string;
    provider_id: string;
    input_tokens: number;
    cached_tokens: number;
    estimated_cost_usd: number;
    within_caps: boolean;
    cap_warning: string;
  } | null>(null);

  // Snapshot diff
  const [diffText, setDiffText] = useState("");
  const [excludedCtx, setExcludedCtx] = useState<string[]>([]);
  const [pluginFindings, setPluginFindings] = useState<
    { plugin_name: string; rule_name: string; severity: string; message: string }[]
  >([]);
  const [pluginSparks, setPluginSparks] = useState<
    { id: string; plugin_name: string; label: string; directive: string }[]
  >([]);
  const [showBrief, setShowBrief] = useState(false);
  const [extractedState, setExtractedState] = useState<{
    deltas: Record<string, unknown>[];
    new_facts: Record<string, unknown>[];
  } | null>(null);
  const [rehearsalPrompt, setRehearsalPrompt] = useState("");
  const [newLockSpan, setNewLockSpan] = useState("");

  const load = useCallback(async () => {
    const data = await api.get<{
      chapter: ChapterCard;
      prose: string;
      snapshots: ChapterSnapshot[];
      pins: ReviewPin[];
      ai_tells: AiTellResult;
      plugin_findings?: { plugin_name: string; rule_name: string; severity: string; message: string }[];
    }>(`/novels/${novelId}/chapters/${chapterId}`);
    setChapter(data.chapter);
    setProse(data.prose);
    setSnapshots(data.snapshots);
    setPins(data.pins);
    setAiTells(data.ai_tells);
    setPluginFindings(data.plugin_findings || []);

    const exParam = excludedCtx.length ? `?exclude=${encodeURIComponent(excludedCtx.join(","))}` : "";
    const [ctx, est, issues, pSparks] = await Promise.all([
      api.get<ContextPacket>(`/novels/${novelId}/engines/context/${chapterId}${exParam}`),
      api.get<typeof costPreview>(`/novels/${novelId}/ai/estimate/${chapterId}`),
      api.post<RegressionIssue[]>(`/novels/${novelId}/engines/regression?chapter_id=${chapterId}`),
      api.get<typeof pluginSparks>("/plugins/spark-actions").catch(() => []),
    ]);
    setContextPacket(ctx);
    setCostPreview(est);
    setRegIssues(issues);
    setPluginSparks(pSparks);
  }, [novelId, chapterId, excludedCtx]);

  useEffect(() => {
    load().catch((e) => setStatusMsg(e.message));
  }, [load]);

  const handleSave = async (createSnap = false) => {
    setBusy(true);
    try {
      const res = await api.put<{
        word_count: number;
        ai_tells: AiTellResult;
        regression_issues: RegressionIssue[];
      }>(`/novels/${novelId}/chapters/${chapterId}/prose`, {
        prose,
        create_snapshot: createSnap,
        snapshot_label: createSnap ? "Director snapshot" : "Manual save",
        commit_message: createSnap ? `snapshot: Ch ${chapter?.number ?? ""} prose` : undefined,
      });
      setAiTells(res.ai_tells);
      setRegIssues(res.regression_issues);
      setStatusMsg(`Saved (${res.word_count} words)${createSnap ? " + Snapshot created" : ""}.`);
      onChapterSaved();
      if (createSnap) {
        await load();
      }
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };

  const handleDraft = async () => {
    setBusy(true);
    setStatusMsg("Drafting chapter with AI Writer...");
    try {
      const res = await api.post<{ prose: string; cost_usd: number; model: string }>(
        `/novels/${novelId}/ai/draft/${chapterId}`,
        { extra_direction: extraDir }
      );
      setProse(res.prose);
      setStatusMsg(`Drafted via ${res.model} ($${res.cost_usd.toFixed(4)}).`);
      await load();
      onChapterSaved();
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Draft failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAutoRepair = async () => {
    setBusy(true);
    setStatusMsg("Running Auto-Repair loop...");
    try {
      const res = await api.post<{ prose: string; repaired: boolean; cost_usd: number; reason?: string }>(
        `/novels/${novelId}/ai/auto-repair/${chapterId}`
      );
      if (res.repaired) {
        setProse(res.prose);
        setStatusMsg(`Auto-repaired ($${res.cost_usd.toFixed(4)}).`);
        await load();
        onChapterSaved();
      } else {
        setStatusMsg(res.reason || "No blocking issues to repair.");
      }
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Auto-repair failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAddPin = async () => {
    if (!pinSelected.trim() || !pinInstruction.trim()) return;
    setBusy(true);
    try {
      const pin = await api.post<ReviewPin>(`/novels/${novelId}/chapters/${chapterId}/pins`, {
        selected_text: pinSelected.trim(),
        instruction: pinInstruction.trim(),
      });
      setPins((p) => [pin, ...p]);
      setPinSelected("");
      setPinInstruction("");
      setStatusMsg("Fix pin added.");
    } finally {
      setBusy(false);
    }
  };

  const handlePatchPin = async (pinId: string) => {
    setBusy(true);
    setStatusMsg("Running Delta Patch Agent...");
    try {
      const res = await api.post<{ pin: ReviewPin; cost_usd: number }>(
        `/novels/${novelId}/ai/patch/${chapterId}/${pinId}`
      );
      setPins((prev) => prev.map((p) => (p.id === pinId ? res.pin : p)));
      setStatusMsg(`Patch ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Patch failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAcceptPin = async (pinId: string) => {
    const res = await api.post<{ prose: string }>(`/novels/${novelId}/chapters/${chapterId}/pins/${pinId}/accept`);
    setProse(res.prose);
    await load();
    setStatusMsg("Fix pin accepted & logged to DPO Voice Dataset.");
  };

  const handleSpark = async (action: string) => {
    const sel = pinSelected.trim() || prose.slice(-800);
    if (!sel) return;
    setBusy(true);
    setStatusMsg(`Running Spark: ${action}...`);
    try {
      const res = await api.post<{ result: string; cost_usd: number }>(
        `/novels/${novelId}/ai/spark/${chapterId}`,
        { selected_text: sel, action }
      );
      setAiOutput(res.result);
      setRightTab("ai");
      setStatusMsg(`Spark done ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Spark failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCritic = async (persona: "beta_reader" | "referee") => {
    setBusy(true);
    setStatusMsg(`Running ${persona === "referee" ? "World Referee" : "Hostile Beta-Reader"}...`);
    try {
      const res = await api.post<{ critique: string; cost_usd: number }>(
        `/novels/${novelId}/ai/critic/${chapterId}`,
        { persona }
      );
      setAiOutput(res.critique);
      setRightTab("ai");
      setStatusMsg(`Critique ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Critic failed");
    } finally {
      setBusy(false);
    }
  };

  const handleEditorial = async (pass_type: "dev_edit" | "line_edit" | "copyedit" | "proofread") => {
    setBusy(true);
    setStatusMsg(`Running Editorial Pass: ${pass_type}...`);
    try {
      const res = await api.post<{ result: string; cost_usd: number }>(
        `/novels/${novelId}/ai/editorial/${chapterId}`,
        { pass_type }
      );
      setAiOutput(res.result);
      setRightTab("ai");
      setStatusMsg(`Editorial pass complete ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Editorial pass failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSubtext = async () => {
    setBusy(true);
    setStatusMsg("Generating 3-line Subtext Primer...");
    try {
      const res = await api.post<{ card: string; cost_usd: number }>(
        `/novels/${novelId}/ai/subtext/${chapterId}`,
        { scene_goal: chapter?.brief || extraDir || "Advance stakes with subtext" }
      );
      setAiOutput(res.card);
      setRightTab("ai");
      setStatusMsg(`Subtext card ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Subtext primer failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExtractState = async () => {
    setBusy(true);
    setStatusMsg("Extracting post-approval state deltas...");
    try {
      const res = await api.post<{
        proposed: { deltas?: Record<string, unknown>[]; new_facts?: Record<string, unknown>[] };
        cost_usd: number;
      }>(`/novels/${novelId}/ai/state-extract/${chapterId}`);
      setExtractedState({
        deltas: res.proposed?.deltas || [],
        new_facts: res.proposed?.new_facts || [],
      });
      setAiOutput(JSON.stringify(res.proposed, null, 2));
      setRightTab("ai");
      setStatusMsg(`State deltas extracted ($${res.cost_usd.toFixed(4)}). Click Apply State to commit.`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "State extract failed");
    } finally {
      setBusy(false);
    }
  };

  const handleApplyState = async () => {
    if (!extractedState) return;
    setBusy(true);
    try {
      const res = await api.post<{ added_deltas: number; added_facts: number; regression_status: string }>(
        `/novels/${novelId}/ai/state-apply/${chapterId}`,
        extractedState
      );
      setExtractedState(null);
      setStatusMsg(`Applied +${res.added_deltas} delta(s), +${res.added_facts} fact(s). Regression: ${res.regression_status}.`);
      await load();
      onChapterSaved();
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Apply state failed");
    } finally {
      setBusy(false);
    }
  };

  const handleFullPipeline = async () => {
    setBusy(true);
    setStatusMsg("Running full harness pipeline (Subtext → Draft → Auto-Repair → Critic)...");
    try {
      const res = await api.post<{
        prose: string;
        repair_passes_run: number;
        total_cost_usd: number;
        critique: string;
        trace: unknown[];
      }>(`/novels/${novelId}/ai/pipeline/${chapterId}`, {
        extra_direction: extraDir,
        include_subtext: true,
        max_repair_passes: 2,
        run_critic: true,
      });
      setProse(res.prose);
      setAiOutput(
        `PIPELINE TRACE:\n${JSON.stringify(res.trace, null, 2)}` +
          (res.critique ? `\n\nCRITIC NOTES:\n${res.critique}` : "")
      );
      setRightTab("ai");
      setStatusMsg(`Pipeline complete (${res.repair_passes_run} repair pass(es), $${res.total_cost_usd.toFixed(4)}).`);
      await load();
      onChapterSaved();
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Pipeline failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRehearsal = async () => {
    if (!rehearsalPrompt.trim() || !chapter) return;
    setBusy(true);
    setStatusMsg("Running in-character roleplay rehearsal...");
    try {
      const res = await api.post<{ transcript: string; cost_usd: number }>(
        `/novels/${novelId}/ai/rehearsal/${chapterId}`,
        {
          character_ids: chapter.present_character_ids,
          prompt: rehearsalPrompt.trim(),
        }
      );
      setAiOutput(res.transcript);
      setRightTab("ai");
      setStatusMsg(`Rehearsal complete ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Rehearsal failed");
    } finally {
      setBusy(false);
    }
  };

  const toggleExcludeCtx = (source: string) => {
    setExcludedCtx((prev) => (prev.includes(source) ? prev.filter((x) => x !== source) : [...prev, source]));
  };

  const saveChapterMeta = async () => {
    if (!chapter) return;
    setBusy(true);
    try {
      const sb = await api.get<{ volumes: unknown[]; arcs: unknown[]; chapters: ChapterCard[] }>(
        `/novels/${novelId}/storyboard`
      );
      const next = {
        ...sb,
        chapters: sb.chapters.map((c) => (c.id === chapter.id ? chapter : c)),
      };
      await api.put(`/novels/${novelId}/storyboard`, next);
      setStatusMsg("Chapter brief & metadata saved.");
      onChapterSaved();
    } finally {
      setBusy(false);
    }
  };

  const handleSnapshotDiff = async (snapId: string) => {
    const res = await api.get<{ diff: string }>(`/novels/${novelId}/chapters/${chapterId}/snapshots/${snapId}/diff`);
    setDiffText(res.diff || "(No differences from current prose)");
  };

  const handleRestoreSnap = async (snapId: string) => {
    const res = await api.post<{ prose: string }>(`/novels/${novelId}/chapters/${chapterId}/snapshots/${snapId}/restore`);
    setProse(res.prose);
    await load();
    setStatusMsg(`Restored from ${snapId}.`);
  };

  const words = prose.trim() ? prose.trim().split(/\s+/).length : 0;

  return (
    <div className="flex h-[calc(100vh-5rem)] flex-col gap-3">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-800 bg-stone-900/70 px-4 py-2.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-amber-400">
              Chapter {chapter?.number ?? "—"}
            </span>
            <h2 className="text-base font-semibold text-stone-100">{chapter?.title ?? "Loading..."}</h2>
            <span className="badge bg-stone-800 text-stone-300">{words} words</span>
            {aiTells && (
              <span
                className={`badge ${
                  aiTells.score > 30 ? "bg-red-950 text-red-300" : "bg-emerald-950 text-emerald-300"
                }`}
              >
                AI-Tell: {aiTells.score}/100
              </span>
            )}
          </div>
          {statusMsg && <div className="mt-0.5 text-[11px] text-amber-300/90">{statusMsg}</div>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          <button className="btn-secondary" onClick={() => setShowBrief(!showBrief)}>
            {showBrief ? "Hide Brief" : "Brief"}
          </button>
          <button className="btn-secondary" onClick={() => handleSave(false)} disabled={busy}>
            <Save className="h-3.5 w-3.5" /> Save
          </button>
          <button className="btn-secondary hidden sm:inline-flex" onClick={() => handleSave(true)} disabled={busy}>
            <History className="h-3.5 w-3.5" /> Snapshot
          </button>
          <button className="btn-primary" onClick={handleDraft} disabled={busy}>
            <Sparkles className="h-3.5 w-3.5" /> Draft
          </button>
          <button className="btn-primary" onClick={handleFullPipeline} disabled={busy} title="Subtext → Draft → Auto-Repair → Critic">
            <Wand2 className="h-3.5 w-3.5" /> Harness
          </button>
          <button className="btn-secondary hidden xl:inline-flex" onClick={handleAutoRepair} disabled={busy}>
            <Wrench className="h-3.5 w-3.5" /> Auto-Repair
          </button>
        </div>
      </div>

      {/* Main Split: Reading Desk + Side Inspector */}
      {showBrief && chapter && (
        <div className="rounded-lg border border-amber-800/50 bg-stone-900/80 p-3 text-xs space-y-2">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
            <input
              className="input md:col-span-2"
              placeholder="Chapter title"
              value={chapter.title}
              onChange={(e) => setChapter({ ...chapter, title: e.target.value })}
            />
            <select
              className="input"
              value={chapter.mode}
              onChange={(e) => setChapter({ ...chapter, mode: e.target.value as ChapterCard["mode"] })}
            >
              <option value="scene">Scene</option>
              <option value="sequel">Sequel</option>
              <option value="hybrid">Hybrid</option>
            </select>
            <input
              type="number"
              min={1}
              max={10}
              className="input"
              title="Tension (1-10)"
              value={chapter.tension}
              onChange={(e) => setChapter({ ...chapter, tension: Number(e.target.value) })}
            />
            <input
              type="number"
              step="0.5"
              className="input"
              title="Story day"
              value={chapter.story_day}
              onChange={(e) => setChapter({ ...chapter, story_day: Number(e.target.value) })}
            />
            <input
              className="input"
              placeholder="Cliffhanger tag"
              value={chapter.cliffhanger_tag}
              onChange={(e) => setChapter({ ...chapter, cliffhanger_tag: e.target.value })}
            />
          </div>
          <div className="flex gap-2">
            <input
              className="input flex-1"
              placeholder="Chapter brief..."
              value={chapter.brief}
              onChange={(e) => setChapter({ ...chapter, brief: e.target.value })}
            />
            <button className="btn-primary shrink-0" onClick={saveChapterMeta} disabled={busy}>
              Save Brief
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-stone-800 pt-2">
            <span className="text-[11px] text-stone-400">Locked spans:</span>
            {chapter.locked_spans.map((sp, idx) => (
              <span key={idx} className="badge bg-amber-950/50 text-amber-200">
                {sp}
                <button
                  className="ml-1 text-stone-400 hover:text-red-300"
                  onClick={() =>
                    setChapter({
                      ...chapter,
                      locked_spans: chapter.locked_spans.filter((_, i) => i !== idx),
                    })
                  }
                >
                  ×
                </button>
              </span>
            ))}
            <input
              className="input w-48 py-1 text-[11px]"
              placeholder="Add phrase to lock..."
              value={newLockSpan}
              onChange={(e) => setNewLockSpan(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && newLockSpan.trim()) {
                  setChapter({
                    ...chapter,
                    locked_spans: [...chapter.locked_spans, newLockSpan.trim()],
                  });
                  setNewLockSpan("");
                }
              }}
            />
          </div>
        </div>
      )}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        <div className="flex min-h-0 flex-col rounded-lg border border-stone-800 bg-stone-900/40 lg:col-span-8">
          <textarea
            aria-label="Chapter prose editor"
            className="h-full w-full resize-none bg-transparent p-6 font-serif text-[16px] leading-8 text-stone-100 placeholder-stone-600 focus:outline-none"
            placeholder="Begin prose here — or click AI Draft to generate from your chapter brief & triggered canon context..."
            value={prose}
            onChange={(e) => setProse(e.target.value)}
            onMouseUp={(e) => {
              const ta = e.currentTarget;
              const sel = ta.value.slice(ta.selectionStart, ta.selectionEnd).trim();
              if (sel.length > 3) setPinSelected(sel);
            }}
          />
        </div>

        {/* Right Panel */}
        <div className="flex min-h-0 flex-col rounded-lg border border-stone-800 bg-stone-900/60 lg:col-span-4">
          <div className="flex border-b border-stone-800 text-[11px] font-medium">
            {[
              { id: "lint", label: "Checks", icon: ShieldAlert },
              { id: "context", label: "Context", icon: Eye },
              { id: "pins", label: `Pins (${pins.length})`, icon: Pin },
              { id: "ai", label: "Spark/Crit", icon: Wand2 },
              { id: "snaps", label: "Snaps", icon: History },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setRightTab(t.id as typeof rightTab)}
                  className={`flex flex-1 items-center justify-center gap-1 border-b-2 py-2.5 transition-colors ${
                    rightTab === t.id
                      ? "border-amber-500 text-amber-400"
                      : "border-transparent text-stone-400 hover:text-stone-200"
                  }`}
                >
                  <Icon className="h-3 w-3" /> {t.label}
                </button>
              );
            })}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
            {rightTab === "lint" && (
              <>
                <div className="rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="mb-1 flex items-center justify-between font-medium text-stone-200">
                    <span>Regression Tests</span>
                    <span className={regIssues.length ? "text-red-400" : "text-emerald-400"}>
                      {regIssues.length ? `${regIssues.length} issue(s)` : "All pass"}
                    </span>
                  </div>
                  {regIssues.map((iss, i) => (
                    <div key={i} className="mt-2 rounded bg-red-950/40 p-2 text-[11px] text-red-200">
                      <div className="font-semibold">
                        [{iss.category.toUpperCase()}] {iss.test_name}
                      </div>
                      <div className="mt-0.5 text-red-300/90">{iss.message}</div>
                      {iss.suggestion && (
                        <div className="mt-1 text-stone-400">Fix: {iss.suggestion}</div>
                      )}
                    </div>
                  ))}
                </div>

                <div className="rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="mb-1 flex items-center justify-between font-medium text-stone-200">
                    <span>AI-Tell Detector</span>
                    <span className="text-amber-300">{aiTells?.score ?? 0}/100</span>
                  </div>
                  {(aiTells?.findings || []).length === 0 ? (
                    <p className="text-stone-500">Clean prose — no structural AI tells flagged.</p>
                  ) : (
                    aiTells?.findings.map((f, i) => (
                      <div key={i} className="mt-2 rounded bg-stone-900 p-2 text-[11px]">
                        <div className="flex items-center gap-1 font-medium text-amber-300">
                          <AlertTriangle className="h-3 w-3" /> {f.rule} ({f.count}x)
                        </div>
                        <p className="mt-0.5 text-stone-300">{f.message}</p>
                        {f.excerpt && (
                          <p className="mt-1 truncate italic text-stone-500">“{f.excerpt}”</p>
                        )}
                      </div>
                    ))
                  )}
                </div>

                {pluginFindings.length > 0 && (
                  <div className="rounded border border-stone-800 bg-stone-950/60 p-2.5">
                    <div className="mb-1 flex items-center justify-between font-medium text-stone-200">
                      <span>Plugin Linters</span>
                      <span className="text-amber-300">{pluginFindings.length}</span>
                    </div>
                    {pluginFindings.map((pf, i) => (
                      <div key={i} className="mt-1.5 rounded bg-stone-900 p-2 text-[11px]">
                        <div className="font-medium text-amber-300">[{pf.plugin_name}] {pf.rule_name}</div>
                        <div className="text-stone-300">{pf.message}</div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {rightTab === "context" && contextPacket && (
              <>
                {costPreview && (
                  <div className="rounded border border-amber-900/50 bg-amber-950/20 p-2.5 text-[11px]">
                    <div className="font-semibold text-amber-300">
                      Est. Cost: ${costPreview.estimated_cost_usd.toFixed(5)} · {costPreview.provider_id}/{costPreview.model}
                    </div>
                    <div className="mt-0.5 text-stone-400">
                      Input ~{costPreview.input_tokens} tok ({costPreview.cached_tokens} cached prefix)
                    </div>
                    {!costPreview.within_caps && (
                      <div className="mt-1 text-red-400">{costPreview.cap_warning}</div>
                    )}
                  </div>
                )}
                <div className="flex justify-between text-[11px] text-stone-400">
                  <span>Budget: {contextPacket.total_tokens} / {contextPacket.token_budget} tok</span>
                  <span>Hash: {contextPacket.cacheable_prefix_hash}</span>
                </div>
                {contextPacket.items.map((it) => {
                  const isExcluded = excludedCtx.includes(it.source);
                  return (
                    <div
                      key={it.source}
                      className={`rounded border p-2 ${
                        it.included && !isExcluded ? "border-stone-800 bg-stone-950/60" : "border-stone-900 opacity-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-stone-200">{it.title}</span>
                        <div className="flex items-center gap-1.5">
                          <span className="badge bg-stone-800 text-stone-400">{it.tokens}t</span>
                          {!it.cacheable && (
                            <button
                              className="text-[10px] text-amber-400 hover:underline"
                              onClick={() => toggleExcludeCtx(it.source)}
                            >
                              {isExcluded ? "Include" : "Exclude"}
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-stone-500">
                        <span className="uppercase">{it.tier}</span>
                        {it.cacheable && <span className="text-emerald-400">• cacheable prefix</span>}
                        <span>• {it.reason}</span>
                      </div>
                    </div>
                  );
                })}
              </>
            )}

            {rightTab === "pins" && (
              <>
                <div className="space-y-2 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">Drop Inline Fix Pin</div>
                  <textarea
                    className="input h-16 text-xs"
                    placeholder="Highlight text in editor (or paste excerpt here)..."
                    value={pinSelected}
                    onChange={(e) => setPinSelected(e.target.value)}
                  />
                  <input
                    className="input text-xs"
                    placeholder="Fix instruction (e.g. 'sharpen subtext, cut adverb')..."
                    value={pinInstruction}
                    onChange={(e) => setPinInstruction(e.target.value)}
                  />
                  <button className="btn-primary w-full justify-center" onClick={handleAddPin} disabled={busy}>
                    <Pin className="h-3 w-3" /> Add Fix Pin
                  </button>
                </div>

                {pins.map((pin) => (
                  <div key={pin.id} className="space-y-1.5 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="badge bg-stone-800 text-amber-300">{pin.status}</span>
                    </div>
                    <p className="italic text-stone-400">“{pin.selected_text.slice(0, 140)}”</p>
                    <p className="text-stone-200">{pin.instruction}</p>
                    {pin.after_patch && (
                      <div className="rounded bg-emerald-950/30 p-2 text-[11px] text-emerald-200">
                        <div className="font-semibold">Proposed patch:</div>
                        <div>{pin.after_patch}</div>
                        {pin.learned_rule && (
                          <div className="mt-1 text-amber-300">Learned rule: {pin.learned_rule}</div>
                        )}
                      </div>
                    )}
                    <div className="flex gap-2">
                      {pin.status === "open" && (
                        <button className="btn-secondary" onClick={() => handlePatchPin(pin.id)} disabled={busy}>
                          Generate Patch
                        </button>
                      )}
                      {pin.status === "patched" && (
                        <button className="btn-primary" onClick={() => handleAcceptPin(pin.id)}>
                          <Check className="h-3 w-3" /> Accept & Learn
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </>
            )}

            {rightTab === "ai" && (
              <>
                <div className="space-y-2 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">Extra Draft Direction</div>
                  <input
                    className="input text-xs"
                    placeholder="Optional nudge for AI Writer..."
                    value={extraDir}
                    onChange={(e) => setExtraDir(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">Director Spark Menu</div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {[
                      ["sensory_texture", "Sensory Texture"],
                      ["sharpen_subtext", "Sharpen Subtext"],
                      ["escalate_tension", "Escalate Tension"],
                      ["three_twists", "3 Alternate Twists"],
                      ["punch_cliffhanger", "Punch Cliffhanger"],
                      ...pluginSparks.map((ps) => [ps.id, `${ps.label} ★`]),
                    ].map(([k, label]) => (
                      <button key={k} className="btn-secondary justify-center text-[11px]" onClick={() => handleSpark(k)} disabled={busy}>
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="space-y-1.5 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">Critics & Referee</div>
                  <div className="flex gap-1.5">
                    <button className="btn-secondary flex-1 justify-center text-[11px]" onClick={() => handleCritic("beta_reader")} disabled={busy}>
                      Hostile Beta-Reader
                    </button>
                    <button className="btn-secondary flex-1 justify-center text-[11px]" onClick={() => handleCritic("referee")} disabled={busy}>
                      World Referee
                    </button>
                  </div>
                </div>
                <div className="space-y-1.5 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">Editorial Pipeline & Tools</div>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button className="btn-secondary justify-center text-[11px]" onClick={() => handleEditorial("dev_edit")} disabled={busy}>Dev Edit</button>
                    <button className="btn-secondary justify-center text-[11px]" onClick={() => handleEditorial("line_edit")} disabled={busy}>Line Edit</button>
                    <button className="btn-secondary justify-center text-[11px]" onClick={() => handleEditorial("copyedit")} disabled={busy}>Copyedit</button>
                    <button className="btn-secondary justify-center text-[11px]" onClick={() => handleEditorial("proofread")} disabled={busy}>Proofread</button>
                    <button className="btn-secondary justify-center text-[11px]" onClick={handleSubtext} disabled={busy}>Subtext Primer</button>
                    <button className="btn-secondary justify-center text-[11px]" onClick={handleExtractState} disabled={busy}>Extract State</button>
                  </div>
                  {extractedState && (
                    <button className="btn-primary w-full justify-center text-[11px]" onClick={handleApplyState} disabled={busy}>
                      <Check className="h-3 w-3" /> Apply Extracted State ({extractedState.deltas.length}d, {extractedState.new_facts.length}f)
                    </button>
                  )}
                </div>
                <div className="space-y-1.5 rounded border border-stone-800 bg-stone-950/60 p-2.5">
                  <div className="font-medium text-stone-200">In-Character Roleplay Rehearsal</div>
                  <div className="flex gap-1.5">
                    <input
                      className="input text-xs"
                      placeholder="Scenario (e.g. Mara confronts Hale)..."
                      value={rehearsalPrompt}
                      onChange={(e) => setRehearsalPrompt(e.target.value)}
                    />
                    <button className="btn-secondary shrink-0 text-[11px]" onClick={handleRehearsal} disabled={busy}>
                      Rehearse
                    </button>
                  </div>
                </div>
                {aiOutput && (
                  <div className="whitespace-pre-wrap rounded border border-amber-900/40 bg-stone-950 p-3 text-[11px] leading-relaxed text-stone-200">
                    {aiOutput}
                  </div>
                )}
              </>
            )}

            {rightTab === "snaps" && (
              <>
                {snapshots.length === 0 && (
                  <p className="text-stone-500">No immutable snapshots yet. Click Snapshot above to save one.</p>
                )}
                {snapshots.map((s) => (
                  <div key={s.id} className="rounded border border-stone-800 bg-stone-950/60 p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-stone-200">{s.label}</span>
                      <span className="badge bg-stone-800 text-stone-400">{s.word_count}w</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-stone-500">{s.id} · {s.created_at.slice(0, 19)}</div>
                    <div className="mt-2 flex gap-2">
                      <button className="btn-secondary text-[11px]" onClick={() => handleSnapshotDiff(s.id)}>
                        Diff
                      </button>
                      <button className="btn-secondary text-[11px]" onClick={() => handleRestoreSnap(s.id)}>
                        <RotateCcw className="h-3 w-3" /> Restore
                      </button>
                    </div>
                  </div>
                ))}
                {diffText && (
                  <pre className="overflow-x-auto rounded border border-stone-800 bg-stone-950 p-2 text-[10px] text-stone-300">
                    {diffText}
                  </pre>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

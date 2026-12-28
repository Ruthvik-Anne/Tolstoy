import { useEffect, useState } from "react";
import {
  Play,
  RefreshCw,
  Sparkles,
  Wrench,
  MessageSquare,
  ShieldAlert,
  FileEdit,
  Eye,
} from "lucide-react";
import { api } from "../../lib/api";
import { Character } from "../../lib/types";
import { StateExtractorPanel } from "./StateExtractorPanel";

interface PluginSparkAction {
  id: string;
  plugin_id: string;
  plugin_name: string;
  label: string;
  directive: string;
}

interface Props {
  novelId: string;
  chapterId: string;
  prose: string;
  selectedText: string;
  tokenBudget: number;
  onReplaceProse: (nextProse: string, wordCount?: number) => void;
  onReplaceSelection: (replacement: string) => void;
  onReload: () => Promise<void>;
  onStatus: (msg: string) => void;
}

const BUILTIN_SPARKS = [
  { id: "sensory_texture", label: "Sensory Texture" },
  { id: "sharpen_subtext", label: "Sharpen Subtext" },
  { id: "escalate_tension", label: "Escalate Tension" },
  { id: "three_twists", label: "3 Alternate Twists" },
  { id: "punch_cliffhanger", label: "Punch Up Cliffhanger" },
];

const EDITORIAL_PASSES = [
  { id: "dev_edit", label: "Dev Edit" },
  { id: "line_edit", label: "Line Edit" },
  { id: "copyedit", label: "Copyedit" },
  { id: "proofread", label: "Proofread" },
];

export function ToolboxPanel({
  novelId,
  chapterId,
  prose,
  selectedText,
  tokenBudget,
  onReplaceProse,
  onReplaceSelection,
  onReload,
  onStatus,
}: Props) {
  const [section, setSection] = useState<"harness" | "spark" | "actors" | "editorial" | "state">("harness");
  const [busy, setBusy] = useState<string | null>(null);
  const [pluginSparks, setPluginSparks] = useState<PluginSparkAction[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);

  // Harness state
  const [extraDir, setExtraDir] = useState("");
  const [includeSubtext, setIncludeSubtext] = useState(true);
  const [includeCritic, setIncludeCritic] = useState(true);
  const [criticPersona, setCriticPersona] = useState<"beta_reader" | "referee">("beta_reader");
  const [maxRepairs, setMaxRepairs] = useState(2);
  // Empty means "use the novel's own chapter length".
  const [targetWords, setTargetWords] = useState("");
  const [planScenes, setPlanScenes] = useState(true);
  const [revise, setRevise] = useState(false);
  const [pipelineTrace, setPipelineTrace] = useState<
    { stage: string; status: string; cost_usd?: number; issues_addressed?: number }[]
  >([]);
  const [subtextCard, setSubtextCard] = useState("");

  // Spark state
  const [sparkOutput, setSparkOutput] = useState("");
  const [sparkLabel, setSparkLabel] = useState("");

  // Actors / Critic state
  const [selectedCharIds, setSelectedCharIds] = useState<string[]>([]);
  const [rehearsalPrompt, setRehearsalPrompt] = useState("");
  const [sceneGoal, setSceneGoal] = useState("");
  const [actorOutput, setActorOutput] = useState("");
  const [actorOutputTitle, setActorOutputTitle] = useState("");

  // Editorial state
  const [editorialType, setEditorialType] = useState("line_edit");
  const [editorialOutput, setEditorialOutput] = useState("");

  useEffect(() => {
    api.get<PluginSparkAction[]>("/plugins/spark-actions").then(setPluginSparks).catch(() => {});
    api
      .get<Character[]>(`/novels/${novelId}/modules/characters`)
      .then((chars) => {
        setCharacters(chars);
        setSelectedCharIds(chars.slice(0, 2).map((c) => c.id));
      })
      .catch(() => {});
  }, [novelId]);

  const runPipeline = async () => {
    setBusy("pipeline");
    onStatus("Running multi-agent harness pipeline...");
    try {
      const res = await api.post<{
        prose: string;
        word_count: number;
        subtext_card: string;
        critique: string;
        repair_passes_run: number;
        total_cost_usd: number;
        trace: { stage: string; status: string; cost_usd?: number; issues_addressed?: number }[];
      }>(`/novels/${novelId}/ai/pipeline/${chapterId}`, {
        extra_direction: extraDir,
        token_budget: tokenBudget,
        include_subtext: includeSubtext,
        max_repair_passes: maxRepairs,
        run_critic: includeCritic,
        critic_persona: criticPersona,
        target_words: targetWords ? Number(targetWords) : null,
        plan_beats: planScenes,
        revise: includeCritic && revise,
      });
      onReplaceProse(res.prose, res.word_count);
      setSubtextCard(res.subtext_card || "");
      setPipelineTrace(res.trace || []);
      if (res.critique) {
        setActorOutputTitle(`Critic (${criticPersona === "referee" ? "World Referee" : "Hostile Beta-Reader"})`);
        setActorOutput(res.critique);
      }
      await onReload();
      onStatus(
        `Harness complete: ${res.word_count}w, ${res.repair_passes_run} repair(s), $${res.total_cost_usd.toFixed(4)}.`
      );
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Pipeline failed.");
    } finally {
      setBusy(null);
    }
  };

  const runAutoRepair = async () => {
    setBusy("repair");
    try {
      const res = await api.post<{
        prose: string;
        repaired: boolean;
        reason?: string;
        issues_addressed?: number;
        cost_usd: number;
      }>(`/novels/${novelId}/ai/auto-repair/${chapterId}`);
      if (res.repaired) {
        onReplaceProse(res.prose);
        await onReload();
        onStatus(`Auto-repaired ${res.issues_addressed ?? 0} issue(s) ($${res.cost_usd.toFixed(4)}).`);
      } else {
        onStatus(res.reason || "No blocking issues found.");
      }
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Auto-repair failed.");
    } finally {
      setBusy(null);
    }
  };

  const runSpark = async (actionId: string, label: string) => {
    const excerpt = (selectedText || prose.slice(-1200)).trim();
    if (!excerpt) {
      onStatus("Add prose or select text before running a Spark action.");
      return;
    }
    setBusy(`spark:${actionId}`);
    try {
      const res = await api.post<{ result: string; cost_usd: number }>(
        `/novels/${novelId}/ai/spark/${chapterId}`,
        { selected_text: excerpt, action: actionId }
      );
      setSparkLabel(label);
      setSparkOutput(res.result);
      onStatus(`Spark "${label}" ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Spark action failed.");
    } finally {
      setBusy(null);
    }
  };

  const runSubtext = async () => {
    setBusy("subtext");
    try {
      const res = await api.post<{ card: string; cost_usd: number }>(
        `/novels/${novelId}/ai/subtext/${chapterId}`,
        { scene_goal: sceneGoal || "Advance scene stakes" }
      );
      setSubtextCard(res.card);
      setActorOutputTitle("Subtext Primer");
      setActorOutput(res.card);
      onStatus(`Subtext primer ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Subtext primer failed.");
    } finally {
      setBusy(null);
    }
  };

  const runRehearsal = async () => {
    if (!rehearsalPrompt.trim() || selectedCharIds.length === 0) return;
    setBusy("rehearsal");
    try {
      const res = await api.post<{ transcript: string; cost_usd: number }>(
        `/novels/${novelId}/ai/rehearsal/${chapterId}`,
        { character_ids: selectedCharIds, prompt: rehearsalPrompt.trim() }
      );
      setActorOutputTitle("Roleplay Rehearsal Transcript");
      setActorOutput(res.transcript);
      onStatus(`Rehearsal complete ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Rehearsal failed.");
    } finally {
      setBusy(null);
    }
  };

  const runCritic = async (persona: "beta_reader" | "referee") => {
    setBusy(`critic:${persona}`);
    try {
      const res = await api.post<{ critique: string; cost_usd: number }>(
        `/novels/${novelId}/ai/critic/${chapterId}`,
        { persona }
      );
      setActorOutputTitle(persona === "referee" ? "World & Power Referee" : "Hostile Beta-Reader");
      setActorOutput(res.critique);
      onStatus(`Critique ready ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Critic pass failed.");
    } finally {
      setBusy(null);
    }
  };

  const runEditorial = async (passType: string) => {
    setBusy(`ed:${passType}`);
    setEditorialType(passType);
    try {
      const res = await api.post<{ pass_type: string; result: string; cost_usd: number }>(
        `/novels/${novelId}/ai/editorial/${chapterId}`,
        { pass_type: passType }
      );
      setEditorialOutput(res.result);
      onStatus(`${passType.replace("_", " ")} complete ($${res.cost_usd.toFixed(4)}).`);
    } catch (e) {
      onStatus(e instanceof Error ? e.message : "Editorial pass failed.");
    } finally {
      setBusy(null);
    }
  };

  const tabs: { key: typeof section; label: string }[] = [
    { key: "harness", label: "Harness" },
    { key: "spark", label: "Sparks" },
    { key: "actors", label: "Critics" },
    { key: "editorial", label: "Edit" },
    { key: "state", label: "State" },
  ];

  return (
    <div className="space-y-3 text-xs">
      <div className="grid grid-cols-5 gap-1 rounded-md border border-stone-800 bg-stone-950 p-1">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setSection(t.key)}
            className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
              section === t.key
                ? "bg-amber-600/20 text-amber-400"
                : "text-stone-400 hover:text-stone-100"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {section === "harness" && (
        <div className="space-y-2.5">
          <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
            <div className="font-semibold text-stone-200">Multi-Agent Harness Pipeline</div>
            <p className="text-[11px] text-stone-400">
              Story Memory → Scene Plan → Writer → Checks → Auto-Repair → Critic → Revision.
            </p>
            <textarea
              rows={2}
              className="input resize-none text-[11px]"
              placeholder="Optional extra direction for this run..."
              value={extraDir}
              onChange={(e) => setExtraDir(e.target.value)}
            />
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-stone-300">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={includeSubtext}
                  onChange={(e) => setIncludeSubtext(e.target.checked)}
                />
                Subtext
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={includeCritic}
                  onChange={(e) => setIncludeCritic(e.target.checked)}
                />
                Critic
              </label>
              <label className="flex items-center gap-1">
                Repairs
                <input
                  type="number"
                  min={0}
                  max={3}
                  className="input w-12 py-0.5 text-[11px]"
                  value={maxRepairs}
                  onChange={(e) => setMaxRepairs(Number(e.target.value))}
                />
              </label>
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={planScenes} onChange={(e) => setPlanScenes(e.target.checked)} />
                Plan scenes
              </label>
              {includeCritic && (
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={revise} onChange={(e) => setRevise(e.target.checked)} />
                  Revise from critique
                </label>
              )}
              <label className="flex items-center gap-1">
                Words
                <input
                  type="number"
                  min={300}
                  max={8000}
                  step={100}
                  placeholder="auto"
                  className="input w-20 py-0.5 text-[11px]"
                  value={targetWords}
                  onChange={(e) => setTargetWords(e.target.value)}
                />
              </label>
            </div>
            {includeCritic && (
              <select
                className="input text-[11px]"
                value={criticPersona}
                onChange={(e) => setCriticPersona(e.target.value as "beta_reader" | "referee")}
              >
                <option value="beta_reader">Hostile Beta-Reader</option>
                <option value="referee">World &amp; Power Referee</option>
              </select>
            )}
            <div className="flex gap-1.5">
              <button
                type="button"
                className="btn-primary flex-1 justify-center text-[11px]"
                disabled={busy !== null}
                onClick={runPipeline}
              >
                {busy === "pipeline" ? (
                  <RefreshCw className="h-3 w-3 animate-spin" />
                ) : (
                  <Play className="h-3 w-3" />
                )}
                {busy === "pipeline" ? "Running..." : "Run Harness"}
              </button>
              <button
                type="button"
                className="btn-secondary text-[11px]"
                disabled={busy !== null || !prose.trim()}
                onClick={runAutoRepair}
              >
                <Wrench className="h-3 w-3" /> Repair
              </button>
            </div>
          </div>

          {pipelineTrace.length > 0 && (
            <div className="space-y-1 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
              <div className="font-semibold text-stone-200">Last Run Trace</div>
              {pipelineTrace.map((t, i) => (
                <div key={i} className="flex items-center justify-between text-[11px] text-stone-400">
                  <span>
                    {t.stage} <span className="text-emerald-400">({t.status})</span>
                  </span>
                  <span className="font-mono text-[10px]">
                    {t.cost_usd !== undefined ? `$${t.cost_usd.toFixed(4)}` : ""}
                  </span>
                </div>
              ))}
            </div>
          )}

          {subtextCard && (
            <div className="space-y-1 rounded-lg border border-amber-800/40 bg-amber-950/20 p-2.5 text-[11px] text-amber-100">
              <div className="font-semibold text-amber-300">Subtext Primer</div>
              <p className="whitespace-pre-wrap">{subtextCard}</p>
            </div>
          )}
        </div>
      )}

      {section === "spark" && (
        <div className="space-y-2.5">
          <p className="text-[11px] text-stone-400">
            {selectedText
              ? "Running on your highlighted editor selection."
              : "No selection — will target the closing excerpt of the chapter."}
          </p>
          <div className="space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">
              Built-in Sparks
            </div>
            <div className="flex flex-wrap gap-1.5">
              {BUILTIN_SPARKS.map((sp) => (
                <button
                  key={sp.id}
                  type="button"
                  disabled={busy !== null}
                  onClick={() => runSpark(sp.id, sp.label)}
                  className="btn-secondary text-[11px]"
                >
                  <Sparkles className="h-3 w-3 text-amber-400" />
                  {busy === `spark:${sp.id}` ? "..." : sp.label}
                </button>
              ))}
            </div>
          </div>

          {pluginSparks.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">
                Plugin Sparks
              </div>
              <div className="flex flex-wrap gap-1.5">
                {pluginSparks.map((ps) => (
                  <button
                    key={ps.id}
                    type="button"
                    disabled={busy !== null}
                    onClick={() => runSpark(ps.id, ps.label)}
                    title={`${ps.plugin_name}: ${ps.directive}`}
                    className="btn-secondary text-[11px]"
                  >
                    <span className="text-amber-400">★</span>
                    {busy === `spark:${ps.id}` ? "..." : ps.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {sparkOutput && (
            <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
              <div className="font-semibold text-amber-400">{sparkLabel}</div>
              <p className="whitespace-pre-wrap font-serif text-[12px] leading-relaxed text-stone-200">
                {sparkOutput}
              </p>
              {selectedText && (
                <button
                  type="button"
                  className="btn-primary w-full justify-center text-[11px]"
                  onClick={() => onReplaceSelection(sparkOutput)}
                >
                  Replace Selected Text
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {section === "actors" && (
        <div className="space-y-2.5">
          {/* Subtext Primer */}
          <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
            <div className="flex items-center gap-1.5 font-semibold text-stone-200">
              <Eye className="h-3.5 w-3.5 text-amber-400" /> Method-Acting Subtext Primer
            </div>
            <input
              className="input text-[11px]"
              placeholder="Scene goal (optional)..."
              value={sceneGoal}
              onChange={(e) => setSceneGoal(e.target.value)}
            />
            <button
              type="button"
              className="btn-secondary w-full justify-center text-[11px]"
              disabled={busy !== null}
              onClick={runSubtext}
            >
              {busy === "subtext" ? "Generating..." : "Generate Subtext Card"}
            </button>
          </div>

          {/* Roleplay Rehearsal */}
          <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
            <div className="flex items-center gap-1.5 font-semibold text-stone-200">
              <MessageSquare className="h-3.5 w-3.5 text-amber-400" /> Roleplay Rehearsal
            </div>
            {characters.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {characters.map((c) => {
                  const active = selectedCharIds.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() =>
                        setSelectedCharIds((prev) =>
                          active ? prev.filter((id) => id !== c.id) : [...prev, c.id]
                        )
                      }
                      className={`badge cursor-pointer ${
                        active ? "bg-amber-600/20 text-amber-400" : "bg-stone-800 text-stone-400"
                      }`}
                    >
                      {c.name}
                    </button>
                  );
                })}
              </div>
            )}
            <textarea
              rows={2}
              className="input resize-none text-[11px]"
              placeholder="Scenario (e.g. 'Mara confronts Hale about the forged seal')..."
              value={rehearsalPrompt}
              onChange={(e) => setRehearsalPrompt(e.target.value)}
            />
            <button
              type="button"
              className="btn-secondary w-full justify-center text-[11px]"
              disabled={busy !== null || !rehearsalPrompt.trim() || selectedCharIds.length === 0}
              onClick={runRehearsal}
            >
              {busy === "rehearsal" ? "Rehearsing..." : "Run Rehearsal"}
            </button>
          </div>

          {/* Critics */}
          <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
            <div className="flex items-center gap-1.5 font-semibold text-stone-200">
              <ShieldAlert className="h-3.5 w-3.5 text-amber-400" /> Critics
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                className="btn-secondary justify-center text-[11px]"
                disabled={busy !== null || !prose.trim()}
                onClick={() => runCritic("beta_reader")}
              >
                {busy === "critic:beta_reader" ? "..." : "Beta-Reader"}
              </button>
              <button
                type="button"
                className="btn-secondary justify-center text-[11px]"
                disabled={busy !== null || !prose.trim()}
                onClick={() => runCritic("referee")}
              >
                {busy === "critic:referee" ? "..." : "World Referee"}
              </button>
            </div>
          </div>

          {actorOutput && (
            <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
              <div className="font-semibold text-amber-400">{actorOutputTitle}</div>
              <p className="whitespace-pre-wrap text-[11px] leading-relaxed text-stone-200">
                {actorOutput}
              </p>
            </div>
          )}
        </div>
      )}

      {section === "editorial" && (
        <div className="space-y-2.5">
          <p className="text-[11px] text-stone-400">
            Run a dedicated editorial pass. Line/Copy/Proof outputs can be applied straight to the editor.
          </p>
          <div className="grid grid-cols-2 gap-1.5">
            {EDITORIAL_PASSES.map((ep) => (
              <button
                key={ep.id}
                type="button"
                className="btn-secondary justify-center text-[11px]"
                disabled={busy !== null || !prose.trim()}
                onClick={() => runEditorial(ep.id)}
              >
                <FileEdit className="h-3 w-3" />
                {busy === `ed:${ep.id}` ? "Running..." : ep.label}
              </button>
            ))}
          </div>

          {editorialOutput && (
            <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-2.5">
              <div className="font-semibold text-amber-400">
                {editorialType.replace("_", " ").toUpperCase()} Result
              </div>
              <p className="max-h-64 overflow-y-auto whitespace-pre-wrap font-serif text-[12px] leading-relaxed text-stone-200">
                {editorialOutput}
              </p>
              {editorialType !== "dev_edit" && (
                <button
                  type="button"
                  className="btn-primary w-full justify-center text-[11px]"
                  onClick={() => {
                    onReplaceProse(editorialOutput);
                    onStatus(`Applied ${editorialType.replace("_", " ")} output to editor (unsaved).`);
                  }}
                >
                  Apply to Editor
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {section === "state" && (
        <StateExtractorPanel
          novelId={novelId}
          chapterId={chapterId}
          prose={prose}
          characters={characters}
          onApplied={onReload}
          onStatus={onStatus}
        />
      )}
    </div>
  );
}

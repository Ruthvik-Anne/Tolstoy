import { useEffect, useState } from "react";
import { Save, Plus, Play, Trash2, CheckCircle2 } from "lucide-react";
import { api } from "../lib/api";
import {
  Character,
  NoteItem,
  NpcGroup,
  PlotData,
  PowerSystem,
  ProgressDelta,
  RegressionIssue,
  RegressionTest,
  ReleaseConfig,
  StyleSheet,
  TimelineData,
  WorldData,
} from "../lib/types";

export type ModuleKind =
  | "characters"
  | "progress"
  | "systems"
  | "world"
  | "plot"
  | "timeline"
  | "tests"
  | "style"
  | "release"
  | "notes";

const rid = (prefix: string) => `${prefix}_${Math.random().toString(16).slice(2, 10)}`;

export function ModulesView({ novelId, module }: { novelId: string; module: ModuleKind }) {
  const [data, setData] = useState<unknown>(null);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [worldLocations, setWorldLocations] = useState<WorldData["locations"]>([]);
  const [rawJson, setRawJson] = useState("");
  const [jsonMode, setJsonMode] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [regIssues, setRegIssues] = useState<RegressionIssue[]>([]);
  const [tlIssues, setTlIssues] = useState<string[]>([]);

  useEffect(() => {
    let active = true;
    setData(null);
    setStatusMsg("");
    setJsonMode(false);
    setRegIssues([]);
    setTlIssues([]);
    api.get<unknown>(`/novels/${novelId}/modules/${module}`)
      .then((res) => {
        if (!active) return;
        setData(res);
        setRawJson(JSON.stringify(res, null, 2));
      })
      .catch((e) => {
        if (!active) return;
        setStatusMsg(`Failed to load ${module}: ${e instanceof Error ? e.message : String(e)}`);
      });
    if (module === "progress" || module === "world" || module === "timeline") {
      api.get<Character[]>(`/novels/${novelId}/modules/characters`).then((res) => {
        if (active) setCharacters(res);
      }).catch(() => {});
    }
    if (module === "timeline") {
      api.get<WorldData>(`/novels/${novelId}/modules/world`).then((res) => {
        if (active) setWorldLocations(res.locations || []);
      }).catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [novelId, module]);

  const save = async (next: unknown) => {
    try {
      const saved = await api.put<unknown>(`/novels/${novelId}/modules/${module}`, next);
      setData(saved);
      setRawJson(JSON.stringify(saved, null, 2));
      setStatusMsg("Saved & auto-committed to novel Git repo.");
    } catch (e) {
      setStatusMsg(`Save failed: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const saveRawJson = async () => {
    try {
      const parsed = JSON.parse(rawJson);
      await save(parsed);
    } catch (e) {
      setStatusMsg(`Invalid JSON: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  if (data === null) return <div className="text-sm text-stone-400">Loading {module}...</div>;

  const titles: Record<ModuleKind, string> = {
    characters: "Character DB",
    progress: "Progress Trackers (Event-Sourced Deltas)",
    systems: "Power Systems",
    world: "World (Locations, Travel Graph, Factions, Rules)",
    plot: "Plot (MICE, Promises, Try/Fail, Open Threads)",
    timeline: "Dual-Axis Timeline & Causal DAG",
    tests: "Story Regression Tests",
    style: "Living Style Sheet & Feedback Memory",
    release: "Release & Backlog Ops",
    notes: "Notes & Research Scratchpad",
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold text-stone-100">{titles[module]}</h2>
          {statusMsg && <div className="text-xs text-emerald-400">{statusMsg}</div>}
        </div>
        <div className="flex gap-2">
          <button className="btn-secondary" onClick={() => setJsonMode(!jsonMode)}>
            {jsonMode ? "Structured View" : "Raw JSON"}
          </button>
          {module === "tests" && (
            <button
              className="btn-primary"
              onClick={async () => {
                const issues = await api.post<RegressionIssue[]>(`/novels/${novelId}/engines/regression`);
                setRegIssues(issues);
                setStatusMsg(issues.length ? `${issues.length} issue(s) found.` : "All regression tests passed!");
              }}
            >
              <Play className="h-3.5 w-3.5" /> Run All Tests
            </button>
          )}
          {module === "timeline" && (
            <button
              className="btn-primary"
              onClick={async () => {
                const res = await api.get<{ issues: string[] }>(`/novels/${novelId}/engines/timeline/validate`);
                setTlIssues(res.issues);
                setStatusMsg(res.issues.length ? `${res.issues.length} conflict(s) found.` : "Timeline DAG valid!");
              }}
            >
              <Play className="h-3.5 w-3.5" /> Validate Timeline
            </button>
          )}
        </div>
      </div>

      {jsonMode ? (
        <div className="card space-y-2">
          <textarea
            className="h-[60vh] w-full rounded bg-stone-950 p-3 font-mono text-xs text-stone-200 focus:outline-none"
            value={rawJson}
            onChange={(e) => setRawJson(e.target.value)}
          />
          <button className="btn-primary" onClick={saveRawJson}>
            <Save className="h-3.5 w-3.5" /> Save JSON
          </button>
        </div>
      ) : module === "characters" ? (
        <CharactersPanel novelId={novelId} items={data as Character[]} onSave={save} />
      ) : module === "progress" ? (
        <ProgressPanel novelId={novelId} deltas={data as ProgressDelta[]} characters={characters} onSave={save} />
      ) : module === "systems" ? (
        <SystemsPanel systems={data as PowerSystem[]} onSave={save} />
      ) : module === "world" ? (
        <WorldPanel world={data as WorldData} onSave={save} />
      ) : module === "plot" ? (
        <PlotPanel plot={data as PlotData} onSave={save} />
      ) : module === "timeline" ? (
        <TimelinePanel
          timeline={data as TimelineData}
          characters={characters}
          locations={worldLocations}
          issues={tlIssues}
          onSave={save}
        />
      ) : module === "tests" ? (
        <TestsPanel tests={data as RegressionTest[]} issues={regIssues} onSave={save} />
      ) : module === "style" ? (
        <StylePanel style={data as StyleSheet} onSave={save} />
      ) : module === "release" ? (
        <ReleasePanel cfg={data as ReleaseConfig} onSave={save} />
      ) : (
        <NotesPanel notes={data as NoteItem[]} onSave={save} />
      )}
    </div>
  );
}

/* ---------------- Characters ---------------- */
function CharactersPanel({
  novelId,
  items,
  onSave,
}: {
  novelId: string;
  items: Character[];
  onSave: (x: Character[]) => void;
}) {
  const [name, setName] = useState("");
  const [role, setRole] = useState("protagonist");
  const [editing, setEditing] = useState<Character | null>(null);
  const [showKnowledge, setShowKnowledge] = useState(false);
  const [newFact, setNewFact] = useState("");
  const [newFactCh, setNewFactCh] = useState(1);
  const [newFactKw, setNewFactKw] = useState("");

  // Relationship linker state
  const [relTarget, setRelTarget] = useState("");
  const [relLabel, setRelLabel] = useState("");
  const [relNote, setRelNote] = useState("");

  // NPC Groups (tracked by class)
  const [npcGroups, setNpcGroups] = useState<NpcGroup[]>([]);
  const [npcName, setNpcName] = useState("");
  const [npcDesc, setNpcDesc] = useState("");

  useEffect(() => {
    api.get<NpcGroup[]>(`/novels/${novelId}/modules/npc_groups`).then(setNpcGroups).catch(() => {});
  }, [novelId]);

  const saveNpcGroups = async (next: NpcGroup[]) => {
    const saved = await api.put<NpcGroup[]>(`/novels/${novelId}/modules/npc_groups`, next);
    setNpcGroups(saved);
  };

  const add = () => {
    if (!name.trim()) return;
    const ch: Character = {
      id: rid("chr"),
      name: name.trim(),
      aliases: [],
      role,
      summary: "",
      status: "alive",
      ghost: "",
      wound: "",
      lie: "",
      truth: "",
      want: "",
      need: "",
      voice_quirks: [],
      subtext_rules: [],
      physical: { eye_color: "", hair: "", build: "", scars: [], clothing_default: "", other: {} },
      knowledge: [],
      relationships: [],
      trigger_keywords: [name.trim().toLowerCase()],
      always_include: false,
    };
    setEditing(ch);
    setShowKnowledge(false);
    onSave([...items, ch]);
    setName("");
  };

  const saveEdit = () => {
    if (!editing) return;
    onSave(items.map((c) => (c.id === editing.id ? editing : c)));
    setEditing(null);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <label className="sr-only" htmlFor="new-char-name">Character name</label>
        <input
          id="new-char-name"
          className="input max-w-xs"
          placeholder="Character name..."
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <label className="sr-only" htmlFor="new-char-role">Character role</label>
        <select
          id="new-char-role"
          className="input max-w-[160px]"
          value={role}
          onChange={(e) => setRole(e.target.value)}
        >
          <option value="protagonist">Protagonist</option>
          <option value="antagonist">Antagonist</option>
          <option value="deuteragonist">Deuteragonist</option>
          <option value="supporting">Supporting</option>
        </select>
        <button className="btn-primary" onClick={add}>
          <Plus className="h-3.5 w-3.5" /> Add Character
        </button>
      </div>

      {editing && (
        <div className="card space-y-4 border-amber-700/50 text-xs">
          <div className="flex items-center justify-between border-b border-stone-800 pb-3">
            <span className="text-base font-semibold text-stone-100">{editing.name}</span>
            <button className="btn-ghost" onClick={() => setEditing(null)}>Close</button>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-stone-400">Name</span>
              <input
                className="input"
                value={editing.name}
                onChange={(e) => setEditing({ ...editing, name: e.target.value })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-stone-400">Role</span>
              <input
                className="input"
                value={editing.role}
                onChange={(e) => setEditing({ ...editing, role: e.target.value })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-stone-400">Status</span>
              <select
                className="input"
                value={editing.status}
                onChange={(e) => setEditing({ ...editing, status: e.target.value as Character["status"] })}
              >
                {["alive", "dead", "unconscious", "missing", "imprisoned"].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-[11px] font-medium text-stone-400">Persona</span>
            <textarea
              rows={3}
              className="input font-serif text-[14px] leading-6"
              placeholder="Who they are — temperament, voice, quirks, and how they carry themselves..."
              value={editing.persona || editing.summary}
              onChange={(e) => setEditing({ ...editing, persona: e.target.value, summary: e.target.value })}
            />
          </label>

          <label className="block space-y-1.5">
            <span className="text-[11px] font-medium text-stone-400">Backstory</span>
            <textarea
              rows={3}
              className="input font-serif text-[14px] leading-6"
              placeholder="Their history and the events that shaped who they are today..."
              value={editing.backstory || ""}
              onChange={(e) => setEditing({ ...editing, backstory: e.target.value })}
            />
          </label>

          <label className="block space-y-1.5">
            <span className="text-[11px] font-medium text-stone-400">Capabilities</span>
            <textarea
              rows={3}
              className="input font-serif text-[14px] leading-6"
              placeholder="Skills, powers, training, strengths, and real limits..."
              value={editing.capabilities || ""}
              onChange={(e) => setEditing({ ...editing, capabilities: e.target.value })}
            />
          </label>

          {/* Relationship Links */}
          <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-3">
            <div className="text-[11px] font-semibold text-stone-300">Relationships with other characters</div>
            <div className="flex flex-wrap gap-2">
              <select
                aria-label="Target character"
                className="input w-44 text-xs"
                value={relTarget}
                onChange={(e) => setRelTarget(e.target.value)}
              >
                <option value="">Select character...</option>
                {items
                  .filter((c) => c.id !== editing.id)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </select>
              <input
                className="input w-40 text-xs"
                placeholder="Relationship (e.g. rival)"
                value={relLabel}
                onChange={(e) => setRelLabel(e.target.value)}
              />
              <input
                className="input flex-1 text-xs"
                placeholder="Short note (optional)..."
                value={relNote}
                onChange={(e) => setRelNote(e.target.value)}
              />
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  if (!relTarget || !relLabel.trim()) return;
                  setEditing({
                    ...editing,
                    relationships: [
                      ...editing.relationships,
                      {
                        target_character_id: relTarget,
                        label: relLabel.trim(),
                        trust: 0,
                        tension: 5,
                        notes: relNote.trim(),
                        since_chapter: 1,
                      },
                    ],
                  });
                  setRelTarget("");
                  setRelLabel("");
                  setRelNote("");
                }}
              >
                Link
              </button>
            </div>
            {editing.relationships.length > 0 && (
              <div className="space-y-1 pt-1">
                {editing.relationships.map((r, idx) => {
                  const tname = items.find((c) => c.id === r.target_character_id)?.name || r.target_character_id;
                  return (
                    <div key={idx} className="flex items-center justify-between text-[11px] text-stone-300">
                      <span>
                        → <strong>{tname}</strong>: <span className="badge bg-stone-800 text-amber-400">{r.label}</span>
                        {r.notes && <span className="ml-1 text-stone-500">({r.notes})</span>}
                      </span>
                      <button
                        className="text-stone-500 hover:text-red-400"
                        onClick={() =>
                          setEditing({
                            ...editing,
                            relationships: editing.relationships.filter((_, i) => i !== idx),
                          })
                        }
                      >
                        remove
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Optional tucked-away continuity knowledge tracker */}
          <div className="border-t border-stone-800 pt-3">
            <button
              type="button"
              className="text-[11px] font-medium text-stone-400 hover:text-stone-100"
              onClick={() => setShowKnowledge((v) => !v)}
            >
              {showKnowledge ? "▾" : "▸"} Continuity knowledge ({editing.knowledge.length} fact{editing.knowledge.length === 1 ? "" : "s"})
            </button>
            {showKnowledge && (
              <div className="mt-2.5 space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-3">
                <p className="text-[11px] text-stone-500">
                  Optional secrets Tolstoy checks so the character never references them before learning them.
                </p>
                <div className="flex flex-wrap gap-2">
                  <input className="input flex-1" placeholder="What they learn..." value={newFact} onChange={(e) => setNewFact(e.target.value)} />
                  <input className="input w-32" placeholder="Trigger word" value={newFactKw} onChange={(e) => setNewFactKw(e.target.value)} />
                  <input type="number" className="input w-20" value={newFactCh} onChange={(e) => setNewFactCh(Number(e.target.value))} title="Chapter learned" />
                  <button
                    className="btn-secondary"
                    onClick={() => {
                      if (!newFact.trim()) return;
                      setEditing({
                        ...editing,
                        knowledge: [
                          ...editing.knowledge,
                          {
                            id: rid("knw"),
                            fact: newFact.trim(),
                            keywords: newFactKw.trim() ? [newFactKw.trim()] : [],
                            truth_status: "true",
                            learned_in_chapter: newFactCh,
                            source: "manual",
                          },
                        ],
                      });
                      setNewFact("");
                      setNewFactKw("");
                    }}
                  >
                    Add Fact
                  </button>
                </div>
                {editing.knowledge.map((k) => (
                  <div key={k.id} className="flex items-center justify-between text-[11px] text-stone-300">
                    <span>[Ch {k.learned_in_chapter}] {k.fact} {k.keywords.length ? `(${k.keywords.join(", ")})` : ""}</span>
                    <button
                      className="text-stone-500 hover:text-red-400"
                      onClick={() => setEditing({ ...editing, knowledge: editing.knowledge.filter((x) => x.id !== k.id) })}
                    >
                      remove
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2">
            <button className="btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
            <button className="btn-primary" onClick={saveEdit}>
              <Save className="h-3.5 w-3.5" /> Save Character
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {items.map((c) => {
          const personaText = c.persona || c.summary;
          return (
            <div key={c.id} className="card space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="truncate text-base font-semibold text-stone-100">{c.name}</span>
                  <span className="badge bg-stone-800 text-amber-400">{c.role}</span>
                  {c.status !== "alive" && (
                    <span className="badge bg-stone-800 text-stone-400">{c.status}</span>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button className="btn-secondary text-[11px]" onClick={() => { setEditing(c); setShowKnowledge(false); }}>
                    Edit
                  </button>
                  <button
                    aria-label={`Delete character ${c.name}`}
                    className="btn-ghost p-2 text-stone-500 hover:text-red-400"
                    onClick={() => onSave(items.filter((x) => x.id !== c.id))}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              {personaText ? (
                <p className="font-serif text-[14px] leading-relaxed text-stone-300">
                  {personaText}
                </p>
              ) : (
                <p className="text-xs text-stone-500">Click Edit to add persona, backstory, and capabilities.</p>
              )}
              {c.backstory && (
                <div className="text-xs text-stone-400">
                  <span className="font-semibold text-stone-300">Backstory: </span>
                  {c.backstory}
                </div>
              )}
              {c.capabilities && (
                <div className="text-xs text-stone-400">
                  <span className="font-semibold text-stone-300">Capabilities: </span>
                  {c.capabilities}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Relationship Tree Overview */}
      {items.some((c) => c.relationships.length > 0) && (
        <div className="card space-y-2.5">
          <div className="text-sm font-semibold text-stone-100">Relationship Tree</div>
          <div className="space-y-1.5 text-xs">
            {items.flatMap((c) =>
              c.relationships.map((r, idx) => {
                const targetName = items.find((x) => x.id === r.target_character_id)?.name || r.target_character_id;
                return (
                  <div key={`${c.id}-${idx}`} className="flex flex-wrap items-center gap-2 rounded bg-stone-950 px-3 py-2">
                    <span className="font-semibold text-stone-100">{c.name}</span>
                    <span className="text-stone-500">──</span>
                    <span className="badge bg-amber-600/20 text-amber-400">{r.label}</span>
                    <span className="text-stone-500">──→</span>
                    <span className="font-semibold text-stone-100">{targetName}</span>
                    {r.notes && <span className="text-[11px] text-stone-500">· {r.notes}</span>}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* NPC Groups (tracked by class, not individual cards) */}
      <div className="card space-y-3">
        <div>
          <div className="text-sm font-semibold text-stone-100">NPC Groups (tracked by class)</div>
          <p className="text-[11px] text-stone-500">
            Background casts tracked as groups — e.g. Academy co-students, people in town, harbor guards.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            className="input w-56 text-xs"
            placeholder="Group name (e.g. Academy Co-students)"
            value={npcName}
            onChange={(e) => setNpcName(e.target.value)}
          />
          <input
            className="input flex-1 text-xs"
            placeholder="How they act, speak, or treat the main cast..."
            value={npcDesc}
            onChange={(e) => setNpcDesc(e.target.value)}
          />
          <button
            className="btn-secondary"
            onClick={() => {
              if (!npcName.trim()) return;
              saveNpcGroups([
                ...npcGroups,
                {
                  id: rid("npc"),
                  name: npcName.trim(),
                  description: npcDesc.trim(),
                  trigger_keywords: [npcName.trim().toLowerCase()],
                },
              ]);
              setNpcName("");
              setNpcDesc("");
            }}
          >
            <Plus className="h-3.5 w-3.5" /> Add Group
          </button>
        </div>
        {npcGroups.length > 0 && (
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
            {npcGroups.map((g) => (
              <div key={g.id} className="flex items-start justify-between gap-2 rounded bg-stone-950 p-3 text-xs">
                <div>
                  <div className="font-semibold text-stone-100">{g.name}</div>
                  {g.description && <p className="mt-0.5 text-stone-400">{g.description}</p>}
                </div>
                <button
                  aria-label={`Delete NPC group ${g.name}`}
                  className="btn-ghost p-2 text-stone-500 hover:text-red-400"
                  onClick={() => saveNpcGroups(npcGroups.filter((x) => x.id !== g.id))}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ---------------- Progress Trackers ---------------- */
function ProgressPanel({
  novelId,
  deltas,
  characters,
  onSave,
}: {
  novelId: string;
  deltas: ProgressDelta[];
  characters: Character[];
  onSave: (x: ProgressDelta[]) => void;
}) {
  const [charId, setCharId] = useState(characters[0]?.id || "");
  const [chNum, setChNum] = useState(1);
  const [summary, setSummary] = useState("");
  const [rankChange, setRankChange] = useState("");
  const [skill, setSkill] = useState("");
  const [simCh, setSimCh] = useState(2);
  const [simResult, setSimResult] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    if (!charId && characters.length) setCharId(characters[0].id);
  }, [characters, charId]);

  const addDelta = () => {
    if (!charId || !summary.trim()) return;
    const d: ProgressDelta = {
      id: rid("prg"),
      character_id: charId,
      chapter_number: chNum,
      story_day: chNum - 1,
      summary: summary.trim(),
      rank_change: rankChange.trim() || null,
      rank_numeric_delta: rankChange.trim() ? 1 : 0,
      rank_reason: "",
      skills_unlocked: skill.trim() ? [skill.trim()] : [],
      skills_lost: [],
      resource_deltas: {},
      fatigue_delta: 0,
      arc_momentum_delta: 0,
    };
    onSave([...deltas, d]);
    setSummary("");
    setRankChange("");
    setSkill("");
  };

  const simulate = async () => {
    if (!charId) return;
    const res = await api.get<Record<string, unknown>>(`/novels/${novelId}/engines/progress/${charId}?at_chapter=${simCh}`);
    setSimResult(res);
  };

  return (
    <div className="space-y-4 text-xs">
      <div className="card space-y-2">
        <div className="font-semibold text-stone-200">Add Progress Delta</div>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
          <select className="input" value={charId} onChange={(e) => setCharId(e.target.value)}>
            {characters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input type="number" className="input" value={chNum} onChange={(e) => setChNum(Number(e.target.value))} placeholder="Chapter #" />
          <input className="input" value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Event summary..." />
          <input className="input" value={rankChange} onChange={(e) => setRankChange(e.target.value)} placeholder="New rank (opt)" />
          <input className="input" value={skill} onChange={(e) => setSkill(e.target.value)} placeholder="Skill unlocked (opt)" />
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" onClick={addDelta}><Plus className="h-3.5 w-3.5" /> Add Delta</button>
          <div className="ml-auto flex items-center gap-2">
            <span className="text-stone-400">Simulate at Ch:</span>
            <input type="number" className="input w-16" value={simCh} onChange={(e) => setSimCh(Number(e.target.value))} />
            <button className="btn-secondary" onClick={simulate}><Play className="h-3 w-3" /> Compute Effective State</button>
          </div>
        </div>
      </div>

      {simResult && (
        <div className="card border-amber-800/60 bg-amber-950/15 space-y-1">
          <div className="font-semibold text-amber-300">
            Effective State: {String(simResult.character_name)} at Chapter {String(simResult.at_chapter)}
          </div>
          <div className="text-stone-300">
            Status: <strong>{String(simResult.status)}</strong> · Rank: <strong>{String(simResult.rank)}</strong> · Skills:{" "}
            <strong>{((simResult.skills_unlocked as string[]) || []).join(", ") || "none"}</strong>
          </div>
          <div className="text-stone-400">
            Active injuries: {((simResult.active_injuries as unknown[]) || []).length} · Resources:{" "}
            {JSON.stringify(simResult.resources || {})}
          </div>
        </div>
      )}

      <div className="space-y-1.5">
        {deltas.map((d) => {
          const cname = characters.find((c) => c.id === d.character_id)?.name || d.character_id;
          return (
            <div key={d.id} className="card flex items-center justify-between py-2.5">
              <div>
                <span className="badge bg-stone-800 text-amber-300 mr-2">Ch {d.chapter_number}</span>
                <strong className="text-stone-100">{cname}</strong> — <span className="text-stone-300">{d.summary}</span>
                {d.rank_change && <span className="ml-2 badge bg-emerald-950 text-emerald-300">Rank → {d.rank_change}</span>}
                {d.skills_unlocked.map((s) => <span key={s} className="ml-1 badge bg-blue-950 text-blue-300">+{s}</span>)}
              </div>
              <button aria-label={`Delete progress delta ${d.summary}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave(deltas.filter((x) => x.id !== d.id))}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
        {deltas.length === 0 && <p className="text-stone-500">No progress deltas recorded yet.</p>}
      </div>
    </div>
  );
}

/* ---------------- Power Systems ---------------- */
function SystemsPanel({ systems, onSave }: { systems: PowerSystem[]; onSave: (x: PowerSystem[]) => void }) {
  const [name, setName] = useState("");
  const [ranks, setRanks] = useState("Novice, Adept, Master");
  const [skillDrafts, setSkillDrafts] = useState<Record<string, { name: string; desc: string; cost: string; cooldown: string }>>({});
  const [limitDrafts, setLimitDrafts] = useState<Record<string, string>>({});

  const add = () => {
    if (!name.trim()) return;
    onSave([...systems, { id: rid("sys"), name: name.trim(), description: "", ranks: ranks.split(",").map((r) => r.trim()).filter(Boolean), scaling_curve: "", hard_limits: [], skills: [] }]);
    setName("");
  };

  const addLimit = (sysId: string) => {
    const val = (limitDrafts[sysId] || "").trim();
    if (!val) return;
    onSave(systems.map((s) => (s.id === sysId ? { ...s, hard_limits: [...s.hard_limits, val] } : s)));
    setLimitDrafts((prev) => ({ ...prev, [sysId]: "" }));
  };

  const addSkill = (sysId: string) => {
    const d = skillDrafts[sysId];
    if (!d?.name?.trim()) return;
    onSave(
      systems.map((s) =>
        s.id === sysId
          ? {
              ...s,
              skills: [
                ...s.skills,
                {
                  id: rid("skl"),
                  name: d.name.trim(),
                  description: d.desc.trim(),
                  min_rank_numeric: 0,
                  prerequisites: [],
                  cost: d.cost.trim(),
                  cooldown: d.cooldown.trim(),
                  counters: [],
                  hard_limit: "",
                  keywords: [d.name.trim().toLowerCase()],
                },
              ],
            }
          : s
      )
    );
    setSkillDrafts((prev) => ({ ...prev, [sysId]: { name: "", desc: "", cost: "", cooldown: "" } }));
  };

  return (
    <div className="space-y-3 text-xs">
      <div className="flex flex-wrap gap-2">
        <input className="input max-w-xs" placeholder="Power system name..." value={name} onChange={(e) => setName(e.target.value)} />
        <input className="input max-w-sm" placeholder="Ranks (comma separated)" value={ranks} onChange={(e) => setRanks(e.target.value)} />
        <button className="btn-primary" onClick={add}><Plus className="h-3.5 w-3.5" /> Add System</button>
      </div>
      {systems.map((sys) => {
        const sd = skillDrafts[sys.id] || { name: "", desc: "", cost: "", cooldown: "" };
        return (
          <div key={sys.id} className="card space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-stone-100">{sys.name}</div>
              <button aria-label={`Delete power system ${sys.name}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave(systems.filter((x) => x.id !== sys.id))}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="text-stone-400">Ranks: <span className="text-amber-300">{sys.ranks.join(" → ")}</span></div>

            {/* Hard Limits */}
            <div className="space-y-1.5 rounded bg-stone-950 p-2.5">
              <div className="font-semibold text-stone-300">Hard Limits ({sys.hard_limits.length})</div>
              <div className="flex gap-2">
                <input
                  className="input text-xs"
                  placeholder="Add hard limit (e.g. 'Iron disrupts ink seals')..."
                  value={limitDrafts[sys.id] || ""}
                  onChange={(e) => setLimitDrafts((prev) => ({ ...prev, [sys.id]: e.target.value }))}
                  onKeyDown={(e) => e.key === "Enter" && addLimit(sys.id)}
                />
                <button className="btn-secondary shrink-0" onClick={() => addLimit(sys.id)}>Add</button>
              </div>
              {sys.hard_limits.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {sys.hard_limits.map((lim, idx) => (
                    <span key={idx} className="badge gap-1 bg-stone-800 text-stone-300">
                      {lim}
                      <button
                        type="button"
                        className="text-stone-500 hover:text-red-400"
                        onClick={() =>
                          onSave(systems.map((s) => (s.id === sys.id ? { ...s, hard_limits: s.hard_limits.filter((_, i) => i !== idx) } : s)))
                        }
                      >×</button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Skills */}
            <div className="space-y-2 rounded bg-stone-950 p-2.5">
              <div className="font-semibold text-stone-300">Skills ({sys.skills.length})</div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                <input
                  className="input text-xs"
                  placeholder="Skill name..."
                  value={sd.name}
                  onChange={(e) => setSkillDrafts((prev) => ({ ...prev, [sys.id]: { ...sd, name: e.target.value } }))}
                />
                <input
                  className="input text-xs"
                  placeholder="Cost (opt)"
                  value={sd.cost}
                  onChange={(e) => setSkillDrafts((prev) => ({ ...prev, [sys.id]: { ...sd, cost: e.target.value } }))}
                />
                <input
                  className="input text-xs"
                  placeholder="Cooldown (opt)"
                  value={sd.cooldown}
                  onChange={(e) => setSkillDrafts((prev) => ({ ...prev, [sys.id]: { ...sd, cooldown: e.target.value } }))}
                />
                <button className="btn-secondary justify-center" onClick={() => addSkill(sys.id)}>
                  <Plus className="h-3.5 w-3.5" /> Add Skill
                </button>
              </div>
              <input
                className="input text-xs"
                placeholder="Skill effect / description..."
                value={sd.desc}
                onChange={(e) => setSkillDrafts((prev) => ({ ...prev, [sys.id]: { ...sd, desc: e.target.value } }))}
              />
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {sys.skills.map((sk) => (
                  <div key={sk.id} className="flex items-start justify-between gap-2 rounded bg-stone-900 p-2.5">
                    <div>
                      <div className="font-semibold text-stone-200">{sk.name}</div>
                      {sk.description && <div className="text-stone-400">{sk.description}</div>}
                      <div className="mt-1 text-[10px] text-stone-500">Cost: {sk.cost || "—"} · Cooldown: {sk.cooldown || "—"}</div>
                    </div>
                    <button
                      aria-label={`Delete skill ${sk.name}`}
                      className="text-stone-500 hover:text-red-400"
                      onClick={() =>
                        onSave(systems.map((s) => (s.id === sys.id ? { ...s, skills: s.skills.filter((x) => x.id !== sk.id) } : s)))
                      }
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        );
      })}
      {systems.length === 0 && <p className="text-stone-500">No power system defined (optional — leave empty for non-system stories).</p>}
    </div>
  );
}

/* ---------------- World ---------------- */
function WorldPanel({ world, onSave }: { world: WorldData; onSave: (x: WorldData) => void }) {
  const [locName, setLocName] = useState("");
  const [locRegion, setLocRegion] = useState("");
  const [ruleTitle, setRuleTitle] = useState("");
  const [ruleLayer, setRuleLayer] = useState<"hard_invariant" | "soft_norm" | "secret">("hard_invariant");
  const [ruleDesc, setRuleDesc] = useState("");

  const [facName, setFacName] = useState("");
  const [facAgenda, setFacAgenda] = useState("");
  const [facPower, setFacPower] = useState(5);

  const [edgeFrom, setEdgeFrom] = useState("");
  const [edgeTo, setEdgeTo] = useState("");
  const [edgeDays, setEdgeDays] = useState(1);
  const [edgeKm, setEdgeKm] = useState(10);
  const [edgeMode, setEdgeMode] = useState("foot");

  const [itemName, setItemName] = useState("");
  const [itemSig, setItemSig] = useState("");
  const [itemDesc, setItemDesc] = useState("");

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 text-xs">
      <div className="card space-y-2.5">
        <div className="text-sm font-semibold text-stone-100">Locations ({world.locations.length})</div>
        <div className="flex gap-2">
          <input className="input" placeholder="Location name..." value={locName} onChange={(e) => setLocName(e.target.value)} />
          <input className="input" placeholder="Region" value={locRegion} onChange={(e) => setLocRegion(e.target.value)} />
          <button
            className="btn-primary shrink-0"
            onClick={() => {
              if (!locName.trim()) return;
              onSave({ ...world, locations: [...world.locations, { id: rid("loc"), name: locName.trim(), region: locRegion, climate: "", description: "", sensory_texture: [], trigger_keywords: [locName.trim().toLowerCase()] }] });
              setLocName(""); setLocRegion("");
            }}
          >Add</button>
        </div>
        {world.locations.map((l) => (
          <div key={l.id} className="flex items-center justify-between rounded bg-stone-950 p-2">
            <div><strong className="text-stone-100">{l.name}</strong> <span className="text-stone-500">({l.region})</span><div className="text-stone-400">{l.description}</div></div>
            <button aria-label={`Delete location ${l.name}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...world, locations: world.locations.filter((x) => x.id !== l.id) })}><Trash2 className="h-3.5 w-3.5" /></button>
          </div>
        ))}
      </div>

      <div className="card space-y-2.5">
        <div className="text-sm font-semibold text-stone-100">World Rules ({world.rules.length})</div>
        <div className="space-y-2">
          <div className="flex gap-2">
            <input className="input flex-1" placeholder="Rule title..." value={ruleTitle} onChange={(e) => setRuleTitle(e.target.value)} />
            <select className="input w-36" value={ruleLayer} onChange={(e) => setRuleLayer(e.target.value as typeof ruleLayer)}>
              <option value="hard_invariant">Hard invariant</option>
              <option value="soft_norm">Soft norm</option>
              <option value="secret">Secret</option>
            </select>
          </div>
          <div className="flex gap-2">
            <input className="input" placeholder="Description..." value={ruleDesc} onChange={(e) => setRuleDesc(e.target.value)} />
            <button
              className="btn-primary shrink-0"
              onClick={() => {
                if (!ruleTitle.trim()) return;
                onSave({ ...world, rules: [...world.rules, { id: rid("rul"), title: ruleTitle.trim(), layer: ruleLayer, description: ruleDesc, keywords: [], always_include: ruleLayer === "hard_invariant" }] });
                setRuleTitle(""); setRuleDesc("");
              }}
            >Add</button>
          </div>
        </div>
        {world.rules.map((r) => (
          <div key={r.id} className="flex items-center justify-between rounded bg-stone-950 p-2">
            <div><span className="badge bg-stone-800 text-amber-300 mr-1.5">{r.layer}</span><strong className="text-stone-100">{r.title}</strong><div className="text-stone-400">{r.description}</div></div>
            <button aria-label={`Delete rule ${r.title}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...world, rules: world.rules.filter((x) => x.id !== r.id) })}><Trash2 className="h-3.5 w-3.5" /></button>
          </div>
        ))}
      </div>

      {/* Factions */}
      <div className="card space-y-2.5">
        <div className="text-sm font-semibold text-stone-100">Factions ({world.factions.length})</div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <input className="input sm:col-span-2" placeholder="Faction name..." value={facName} onChange={(e) => setFacName(e.target.value)} />
          <input type="number" min={1} max={10} className="input" placeholder="Power 1-10" value={facPower} onChange={(e) => setFacPower(Number(e.target.value))} />
        </div>
        <div className="flex gap-2">
          <input className="input" placeholder="Agenda / goal..." value={facAgenda} onChange={(e) => setFacAgenda(e.target.value)} />
          <button
            className="btn-primary shrink-0"
            onClick={() => {
              if (!facName.trim()) return;
              onSave({
                ...world,
                factions: [
                  ...world.factions,
                  { id: rid("fac"), name: facName.trim(), agenda: facAgenda.trim(), power_level: Math.max(1, Math.min(10, facPower)), territory: "", trigger_keywords: [facName.trim().toLowerCase()] },
                ],
              });
              setFacName(""); setFacAgenda("");
            }}
          >Add</button>
        </div>
        {world.factions.map((f) => (
          <div key={f.id} className="flex items-center justify-between rounded bg-stone-950 p-2.5">
            <div>
              <strong className="text-stone-100">{f.name}</strong> <span className="badge bg-stone-800 text-stone-400">Power {f.power_level}/10</span>
              <div className="text-stone-400">{f.agenda}</div>
            </div>
            <button aria-label={`Delete faction ${f.name}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...world, factions: world.factions.filter((x) => x.id !== f.id) })}>
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Items */}
      <div className="card space-y-2.5">
        <div className="text-sm font-semibold text-stone-100">Items &amp; Artifacts ({world.items.length})</div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <input className="input" placeholder="Item name..." value={itemName} onChange={(e) => setItemName(e.target.value)} />
          <input className="input" placeholder="Significance (opt)" value={itemSig} onChange={(e) => setItemSig(e.target.value)} />
        </div>
        <div className="flex gap-2">
          <input className="input" placeholder="Description..." value={itemDesc} onChange={(e) => setItemDesc(e.target.value)} />
          <button
            className="btn-primary shrink-0"
            onClick={() => {
              if (!itemName.trim()) return;
              onSave({
                ...world,
                items: [
                  ...world.items,
                  { id: rid("itm"), name: itemName.trim(), description: itemDesc.trim(), significance: itemSig.trim(), trigger_keywords: [itemName.trim().toLowerCase()] },
                ],
              });
              setItemName(""); setItemSig(""); setItemDesc("");
            }}
          >Add</button>
        </div>
        {world.items.map((it) => (
          <div key={it.id} className="flex items-center justify-between rounded bg-stone-950 p-2.5">
            <div>
              <strong className="text-stone-100">{it.name}</strong>
              {it.significance && <span className="ml-2 text-amber-400">· {it.significance}</span>}
              {it.description && <div className="text-stone-400">{it.description}</div>}
            </div>
            <button aria-label={`Delete item ${it.name}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...world, items: world.items.filter((x) => x.id !== it.id) })}>
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Travel Graph Edges */}
      <div className="card space-y-2.5 lg:col-span-2">
        <div className="text-sm font-semibold text-stone-100">Travel Graph Edges ({world.edges.length})</div>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
          <select className="input" value={edgeFrom} onChange={(e) => setEdgeFrom(e.target.value)}>
            <option value="">From location...</option>
            {world.locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          <select className="input" value={edgeTo} onChange={(e) => setEdgeTo(e.target.value)}>
            <option value="">To location...</option>
            {world.locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          <input type="number" step="0.25" className="input" placeholder="Days" value={edgeDays} onChange={(e) => setEdgeDays(Number(e.target.value))} />
          <input type="number" className="input" placeholder="km" value={edgeKm} onChange={(e) => setEdgeKm(Number(e.target.value))} />
          <input className="input" placeholder="Mode (foot/horse)" value={edgeMode} onChange={(e) => setEdgeMode(e.target.value)} />
          <button
            className="btn-primary justify-center"
            onClick={() => {
              if (!edgeFrom || !edgeTo || edgeFrom === edgeTo) return;
              onSave({
                ...world,
                edges: [
                  ...world.edges,
                  { id: rid("edg"), from_location_id: edgeFrom, to_location_id: edgeTo, distance_km: edgeKm, travel_mode: edgeMode || "foot", travel_days: edgeDays, bidirectional: true, notes: "" },
                ],
              });
            }}
          >Add Route</button>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {world.edges.map((e) => {
            const fromN = world.locations.find((l) => l.id === e.from_location_id)?.name || e.from_location_id;
            const toN = world.locations.find((l) => l.id === e.to_location_id)?.name || e.to_location_id;
            return (
              <div key={e.id} className="flex items-center justify-between rounded bg-stone-950 p-2.5 text-stone-300">
                <span>{fromN} ↔ {toN} · <strong>{e.travel_days}d</strong> ({e.travel_mode}, {e.distance_km} km)</span>
                <button aria-label="Delete travel route" className="btn-ghost p-1.5 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...world, edges: world.edges.filter((x) => x.id !== e.id) })}>
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

/* ---------------- Plot ---------------- */
function PlotPanel({ plot, onSave }: { plot: PlotData; onSave: (x: PlotData) => void }) {
  const [threadTitle, setThreadTitle] = useState("");
  const [threadUrgency, setThreadUrgency] = useState(6);

  const [miceType, setMiceType] = useState<"milieu" | "inquiry" | "character" | "event">("event");
  const [miceTitle, setMiceTitle] = useState("");
  const [miceOpenCh, setMiceOpenCh] = useState(1);

  const [promTitle, setPromTitle] = useState("");
  const [promText, setPromText] = useState("");
  const [promCh, setPromCh] = useState(1);

  const [tfGoal, setTfGoal] = useState("");
  const [tfCh, setTfCh] = useState(1);
  const [tfOutcome, setTfOutcome] = useState("no_and");

  return (
    <div className="space-y-4 text-xs">
      <div className="card space-y-2">
        <div className="text-sm font-semibold text-stone-100">Open Threads ({plot.open_threads.length})</div>
        <div className="flex flex-wrap gap-2">
          <input className="input flex-1" placeholder="New open plot thread..." value={threadTitle} onChange={(e) => setThreadTitle(e.target.value)} />
          <input type="number" min={1} max={10} className="input w-20" title="Urgency (1-10)" value={threadUrgency} onChange={(e) => setThreadUrgency(Number(e.target.value))} />
          <button
            className="btn-primary shrink-0"
            onClick={() => {
              if (!threadTitle.trim()) return;
              onSave({ ...plot, open_threads: [...plot.open_threads, { id: rid("thr"), title: threadTitle.trim(), description: "", opened_chapter: 1, last_touched_chapter: 1, urgency: Math.max(1, Math.min(10, threadUrgency)), resolved: false, keywords: [] }] });
              setThreadTitle("");
            }}
          >Add Thread</button>
        </div>
        {plot.open_threads.map((t) => (
          <div key={t.id} className="flex items-center justify-between gap-2 rounded bg-stone-950 p-2">
            <div>
              <strong className={t.resolved ? "line-through text-stone-500" : "text-stone-100"}>{t.title}</strong>
              <span className="ml-2 badge bg-stone-800 text-amber-300">U{t.urgency} · Last Ch {t.last_touched_chapter}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                className="btn-secondary text-[11px]"
                onClick={() => onSave({ ...plot, open_threads: plot.open_threads.map((x) => (x.id === t.id ? { ...x, resolved: !x.resolved } : x)) })}
              >{t.resolved ? "Reopen" : "Resolve"}</button>
              <button aria-label={`Delete thread ${t.title}`} className="btn-ghost p-1.5 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...plot, open_threads: plot.open_threads.filter((x) => x.id !== t.id) })}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* MICE Quotient Threads */}
        <div className="card space-y-2.5">
          <div className="text-sm font-semibold text-stone-100">MICE Threads ({plot.mice_threads.length})</div>
          <div className="flex flex-wrap gap-2">
            <select className="input w-28" value={miceType} onChange={(e) => setMiceType(e.target.value as typeof miceType)}>
              <option value="milieu">Milieu</option>
              <option value="inquiry">Inquiry</option>
              <option value="character">Character</option>
              <option value="event">Event</option>
            </select>
            <input className="input flex-1" placeholder="MICE thread title..." value={miceTitle} onChange={(e) => setMiceTitle(e.target.value)} />
            <input type="number" className="input w-16" title="Opened chapter" value={miceOpenCh} onChange={(e) => setMiceOpenCh(Number(e.target.value))} />
            <button
              className="btn-secondary shrink-0"
              onClick={() => {
                if (!miceTitle.trim()) return;
                onSave({ ...plot, mice_threads: [...plot.mice_threads, { id: rid("mice"), type: miceType, title: miceTitle.trim(), description: "", opened_chapter: miceOpenCh, closed_chapter: null, status: "open" }] });
                setMiceTitle("");
              }}
            >Add</button>
          </div>
          {plot.mice_threads.map((m) => (
            <div key={m.id} className="flex items-center justify-between gap-2 rounded bg-stone-950 p-2">
              <div>
                <span className="badge bg-stone-800 text-amber-300 mr-2 uppercase">{m.type}</span>
                <span className="text-stone-200">{m.title}</span>
                <span className="ml-2 text-stone-500">Ch {m.opened_chapter}→{m.closed_chapter ?? "open"}</span>
              </div>
              <button aria-label={`Delete MICE thread ${m.title}`} className="text-stone-500 hover:text-red-400" onClick={() => onSave({ ...plot, mice_threads: plot.mice_threads.filter((x) => x.id !== m.id) })}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>

        {/* Promises & Payoffs */}
        <div className="card space-y-2.5">
          <div className="text-sm font-semibold text-stone-100">Promises &amp; Payoffs ({plot.promises.length})</div>
          <div className="flex flex-wrap gap-2">
            <input className="input flex-1" placeholder="Promise title..." value={promTitle} onChange={(e) => setPromTitle(e.target.value)} />
            <input type="number" className="input w-16" title="Planted chapter" value={promCh} onChange={(e) => setPromCh(Number(e.target.value))} />
          </div>
          <div className="flex gap-2">
            <input className="input flex-1" placeholder="What was promised / foreshadowed..." value={promText} onChange={(e) => setPromText(e.target.value)} />
            <button
              className="btn-secondary shrink-0"
              onClick={() => {
                if (!promTitle.trim()) return;
                onSave({ ...plot, promises: [...plot.promises, { id: rid("prp"), title: promTitle.trim(), promise_text: promText.trim(), planted_chapter: promCh, progress_chapters: [], payoff_chapter: null, status: "promised" }] });
                setPromTitle(""); setPromText("");
              }}
            >Add</button>
          </div>
          {plot.promises.map((p) => (
            <div key={p.id} className="flex items-start justify-between gap-2 rounded bg-stone-950 p-2">
              <div>
                <strong className="text-stone-100">{p.title}</strong> <span className="text-stone-500">Ch {p.planted_chapter}</span>
                {p.promise_text && <div className="text-stone-400">{p.promise_text}</div>}
              </div>
              <div className="flex items-center gap-1.5">
                <select
                  className="rounded bg-stone-900 px-1.5 py-0.5 text-[10px] text-stone-300"
                  value={p.status}
                  onChange={(e) => onSave({ ...plot, promises: plot.promises.map((x) => (x.id === p.id ? { ...x, status: e.target.value } : x)) })}
                >
                  <option value="promised">promised</option>
                  <option value="progressing">progressing</option>
                  <option value="paid">paid</option>
                  <option value="overdue">overdue</option>
                </select>
                <button aria-label={`Delete promise ${p.title}`} className="text-stone-500 hover:text-red-400" onClick={() => onSave({ ...plot, promises: plot.promises.filter((x) => x.id !== p.id) })}>
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Try/Fail Cycles */}
      <div className="card space-y-2.5">
        <div className="text-sm font-semibold text-stone-100">Try / Fail Cycles ({plot.try_fail_cycles.length})</div>
        <div className="flex flex-wrap gap-2">
          <input className="input flex-1" placeholder="Goal attempted..." value={tfGoal} onChange={(e) => setTfGoal(e.target.value)} />
          <input type="number" className="input w-20" title="Chapter #" value={tfCh} onChange={(e) => setTfCh(Number(e.target.value))} />
          <select className="input w-28" value={tfOutcome} onChange={(e) => setTfOutcome(e.target.value)}>
            <option value="no_and">No, and</option>
            <option value="yes_but">Yes, but</option>
            <option value="yes">Yes</option>
            <option value="no">No</option>
          </select>
          <button
            className="btn-secondary shrink-0"
            onClick={() => {
              if (!tfGoal.trim()) return;
              onSave({ ...plot, try_fail_cycles: [...plot.try_fail_cycles, { id: rid("tfc"), goal: tfGoal.trim(), chapter_number: tfCh, outcome: tfOutcome, notes: "" }] });
              setTfGoal("");
            }}
          >Add</button>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {plot.try_fail_cycles.map((tf) => (
            <div key={tf.id} className="flex items-center justify-between rounded bg-stone-950 p-2">
              <div>
                <span className="badge bg-stone-800 text-amber-300 mr-1.5">Ch {tf.chapter_number}</span>
                <strong className="text-stone-200">{tf.goal}</strong>
                <span className="ml-2 text-stone-400">→ {tf.outcome.replace("_", ", ")}</span>
              </div>
              <button aria-label="Delete try/fail cycle" className="text-stone-500 hover:text-red-400" onClick={() => onSave({ ...plot, try_fail_cycles: plot.try_fail_cycles.filter((x) => x.id !== tf.id) })}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ---------------- Timeline ---------------- */
function TimelinePanel({
  timeline,
  characters,
  locations,
  issues,
  onSave,
}: {
  timeline: TimelineData;
  characters: Character[];
  locations: WorldData["locations"];
  issues: string[];
  onSave: (x: TimelineData) => void;
}) {
  const [title, setTitle] = useState("");
  const [day, setDay] = useState(0);
  const [chNum, setChNum] = useState(1);
  const [swimlane, setSwimlane] = useState("main");
  const [locId, setLocId] = useState("");
  const [isFlashback, setIsFlashback] = useState(false);
  const [evCharIds, setEvCharIds] = useState<string[]>([]);

  const [edgeFrom, setEdgeFrom] = useState("");
  const [edgeTo, setEdgeTo] = useState("");
  const [edgeRel, setEdgeRel] = useState<"causes" | "requires" | "blocks" | "deadline">("causes");

  const [showCal, setShowCal] = useState(false);
  const [calDraft, setCalDraft] = useState(timeline.calendar);

  const toggleEvChar = (cid: string) =>
    setEvCharIds((prev) => (prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]));

  return (
    <div className="space-y-3 text-xs">
      {issues.length > 0 && (
        <div className="card border-red-900/50 bg-red-950/20 text-red-200 space-y-1">
          {issues.map((iss, idx) => <div key={idx}>• {iss}</div>)}
        </div>
      )}

      {/* Calendar Settings */}
      <div className="card space-y-2">
        <div className="flex items-center justify-between">
          <div className="font-semibold text-stone-200">
            Calendar: {timeline.calendar.name} ({timeline.calendar.era_label}, {timeline.calendar.days_per_year}d/yr)
          </div>
          <button className="btn-ghost text-[11px]" onClick={() => { setCalDraft(timeline.calendar); setShowCal((v) => !v); }}>
            {showCal ? "Close" : "Configure Calendar"}
          </button>
        </div>
        {showCal && (
          <div className="grid grid-cols-1 gap-2 border-t border-stone-800 pt-2 sm:grid-cols-5">
            <input className="input" placeholder="Calendar name" value={calDraft.name} onChange={(e) => setCalDraft({ ...calDraft, name: e.target.value })} />
            <input className="input" placeholder="Era label" value={calDraft.era_label} onChange={(e) => setCalDraft({ ...calDraft, era_label: e.target.value })} />
            <input type="number" className="input" placeholder="Days/year" value={calDraft.days_per_year} onChange={(e) => setCalDraft({ ...calDraft, days_per_year: Number(e.target.value) })} />
            <input className="input" placeholder="Countdown label" value={calDraft.countdown_label} onChange={(e) => setCalDraft({ ...calDraft, countdown_label: e.target.value })} />
            <button className="btn-primary justify-center" onClick={() => { onSave({ ...timeline, calendar: calDraft }); setShowCal(false); }}>Save</button>
          </div>
        )}
      </div>

      {/* Add Event */}
      <div className="card space-y-2">
        <div className="font-semibold text-stone-200">Add Timeline Event</div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
          <input className="input col-span-2" placeholder="New timeline event..." value={title} onChange={(e) => setTitle(e.target.value)} />
          <input type="number" step="0.5" className="input" placeholder="Story day" value={day} onChange={(e) => setDay(Number(e.target.value))} />
          <input type="number" className="input" placeholder="Ch #" value={chNum} onChange={(e) => setChNum(Number(e.target.value))} />
          <input className="input" placeholder="Swimlane" value={swimlane} onChange={(e) => setSwimlane(e.target.value)} />
          <select className="input" value={locId} onChange={(e) => setLocId(e.target.value)}>
            <option value="">Location...</option>
            {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-stone-300">
            <input type="checkbox" checked={isFlashback} onChange={(e) => setIsFlashback(e.target.checked)} />
            Flashback
          </label>
          {characters.map((c) => {
            const active = evCharIds.includes(c.id);
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => toggleEvChar(c.id)}
                className={`badge cursor-pointer ${active ? "bg-amber-600/20 text-amber-400" : "bg-stone-800 text-stone-400"}`}
              >
                {c.name}
              </button>
            );
          })}
          <button
            className="btn-primary ml-auto"
            onClick={() => {
              if (!title.trim()) return;
              onSave({
                ...timeline,
                events: [
                  ...timeline.events,
                  {
                    id: rid("ev"),
                    title: title.trim(),
                    description: "",
                    story_day: day,
                    story_hour: 0,
                    era: timeline.calendar.era_label,
                    release_order: timeline.events.length + 1,
                    chapter_number: chNum,
                    swimlane: swimlane.trim() || "main",
                    character_ids: evCharIds,
                    location_id: locId || null,
                    is_flashback: isFlashback,
                  },
                ],
              });
              setTitle("");
              setEvCharIds([]);
            }}
          >Add Event</button>
        </div>
      </div>

      {/* Events List */}
      <div className="space-y-1.5">
        {[...timeline.events].sort((a, b) => a.story_day - b.story_day).map((ev) => {
          const locName = locations.find((l) => l.id === ev.location_id)?.name;
          return (
            <div key={ev.id} className="card flex items-center justify-between py-2.5">
              <div>
                <strong className="text-stone-100">{ev.title}</strong>
                <span className="ml-2 badge bg-stone-800 text-amber-300">Day {ev.story_day} · Ch {ev.chapter_number ?? "-"}</span>
                <span className="ml-1 badge bg-stone-800 text-stone-400">{ev.swimlane}</span>
                {ev.is_flashback && <span className="ml-1 badge bg-blue-950 text-blue-300">flashback</span>}
                {locName && <span className="ml-1 text-stone-500">@ {locName}</span>}
                {ev.description && <div className="text-stone-400 mt-0.5">{ev.description}</div>}
              </div>
              <button aria-label={`Delete timeline event ${ev.title}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave({ ...timeline, events: timeline.events.filter((x) => x.id !== ev.id) })}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>

      {/* Causal Edges */}
      <div className="card space-y-2">
        <div className="font-semibold text-stone-200">Causal DAG Edges ({timeline.causal_edges.length})</div>
        <div className="flex flex-wrap gap-2">
          <select className="input flex-1" value={edgeFrom} onChange={(e) => setEdgeFrom(e.target.value)}>
            <option value="">From event...</option>
            {timeline.events.map((ev) => <option key={ev.id} value={ev.id}>{ev.title} (D{ev.story_day})</option>)}
          </select>
          <select className="input w-28" value={edgeRel} onChange={(e) => setEdgeRel(e.target.value as typeof edgeRel)}>
            <option value="causes">causes</option>
            <option value="requires">requires</option>
            <option value="blocks">blocks</option>
            <option value="deadline">deadline</option>
          </select>
          <select className="input flex-1" value={edgeTo} onChange={(e) => setEdgeTo(e.target.value)}>
            <option value="">To event...</option>
            {timeline.events.map((ev) => <option key={ev.id} value={ev.id}>{ev.title} (D{ev.story_day})</option>)}
          </select>
          <button
            className="btn-secondary shrink-0"
            onClick={() => {
              if (!edgeFrom || !edgeTo || edgeFrom === edgeTo) return;
              onSave({
                ...timeline,
                causal_edges: [...timeline.causal_edges, { id: rid("csl"), from_event_id: edgeFrom, to_event_id: edgeTo, relation: edgeRel, notes: "" }],
              });
            }}
          >Link</button>
        </div>
        {timeline.causal_edges.map((ce) => {
          const fromT = timeline.events.find((e) => e.id === ce.from_event_id)?.title || ce.from_event_id;
          const toT = timeline.events.find((e) => e.id === ce.to_event_id)?.title || ce.to_event_id;
          return (
            <div key={ce.id} className="flex items-center justify-between rounded bg-stone-950 px-2.5 py-1.5">
              <span><strong>{fromT}</strong> <span className="badge bg-stone-800 text-amber-300 mx-1">{ce.relation}</span> <strong>{toT}</strong></span>
              <button aria-label="Delete causal edge" className="text-stone-500 hover:text-red-400" onClick={() => onSave({ ...timeline, causal_edges: timeline.causal_edges.filter((x) => x.id !== ce.id) })}>
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ---------------- Regression Tests ---------------- */
function TestsPanel({ tests, issues, onSave }: { tests: RegressionTest[]; issues: RegressionIssue[]; onSave: (x: RegressionTest[]) => void }) {
  const [name, setName] = useState("");
  const [pattern, setPattern] = useState("");
  const [ruleType, setRuleType] = useState<"must_contain" | "must_not_contain" | "regex_forbidden">("must_not_contain");
  return (
    <div className="space-y-3 text-xs">
      <div className="card flex flex-wrap gap-2">
        <input className="input max-w-xs" placeholder="Custom test name..." value={name} onChange={(e) => setName(e.target.value)} />
        <select className="input max-w-[170px]" value={ruleType} onChange={(e) => setRuleType(e.target.value as typeof ruleType)}>
          <option value="must_not_contain">Must Not Contain</option>
          <option value="must_contain">Must Contain</option>
          <option value="regex_forbidden">Forbidden Regex</option>
        </select>
        <input className="input flex-1" placeholder="Phrase or regex pattern..." value={pattern} onChange={(e) => setPattern(e.target.value)} />
        <button
          className="btn-primary"
          onClick={() => {
            if (!name.trim() || !pattern.trim()) return;
            onSave([...tests, { id: rid("tst"), name: name.trim(), category: "custom", description: `${ruleType}: ${pattern}`, rule_type: ruleType, pattern: pattern.trim(), applies_from_chapter: 1, severity: "warning", enabled: true }]);
            setName(""); setPattern("");
          }}
        >Add Test</button>
      </div>
      {issues.length > 0 ? (
        <div className="card border-red-900/50 bg-red-950/20 space-y-1.5">
          <div className="font-semibold text-red-300">Latest Run Issues ({issues.length})</div>
          {issues.map((i, idx) => <div key={idx} className="text-red-200">Ch {i.chapter_number} · <strong>{i.test_name}:</strong> {i.message}</div>)}
        </div>
      ) : (
        <div className="flex items-center gap-1.5 text-emerald-400 text-[11px]"><CheckCircle2 className="h-3.5 w-3.5" /> Zero active regression failures reported.</div>
      )}
      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
        {tests.map((t) => (
          <div key={t.id} className="card flex items-start justify-between gap-2">
            <div>
              <div className="font-semibold text-stone-100">{t.name}</div>
              <div className="text-stone-400">{t.description}</div>
              <div className="mt-1 flex gap-1.5"><span className="badge bg-stone-800 text-amber-300">{t.category}</span><span className="badge bg-stone-800 text-stone-400">{t.severity}</span></div>
            </div>
            <input type="checkbox" checked={t.enabled} onChange={(e) => onSave(tests.map((x) => (x.id === t.id ? { ...x, enabled: e.target.checked } : x)))} />
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------------- Style Sheet ---------------- */
function StylePanel({ style, onSave }: { style: StyleSheet; onSave: (x: StyleSheet) => void }) {
  const [draft, setDraft] = useState(style);
  const [anchor, setAnchor] = useState("");
  return (
    <div className="card space-y-4 text-xs">
      <div className="grid grid-cols-2 gap-3 max-w-md">
        <div>
          <label className="mb-1 block text-stone-400">Dictionary</label>
          <select className="input" value={draft.dictionary} onChange={(e) => setDraft({ ...draft, dictionary: e.target.value as StyleSheet["dictionary"] })}>
            {["US", "UK", "CA", "AU", "custom"].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-stone-400">Max em-dashes / 1k words</label>
          <input type="number" className="input" value={draft.max_em_dashes_per_1000_words} onChange={(e) => setDraft({ ...draft, max_em_dashes_per_1000_words: Number(e.target.value) })} />
        </div>
      </div>
      <div>
        <label className="mb-1 block text-stone-400">Voice Anchors</label>
        <div className="flex gap-2 mb-2">
          <input className="input" placeholder="Add voice anchor rule..." value={anchor} onChange={(e) => setAnchor(e.target.value)} />
          <button className="btn-secondary" onClick={() => { if (!anchor.trim()) return; setDraft({ ...draft, voice_anchors: [...draft.voice_anchors, anchor.trim()] }); setAnchor(""); }}>Add</button>
        </div>
        <ul className="space-y-1">{draft.voice_anchors.map((a, idx) => <li key={idx} className="rounded bg-stone-950 px-2.5 py-1.5 text-stone-200">{a}</li>)}</ul>
      </div>
      <div>
        <label className="mb-1 block text-stone-400">Learned Feedback Memory ({draft.feedback_memory.length})</label>
        <div className="space-y-1">
          {draft.feedback_memory.map((f, idx) => <div key={idx} className="rounded bg-amber-950/30 px-2.5 py-1.5 text-amber-200">{f}</div>)}
          {draft.feedback_memory.length === 0 && <p className="text-stone-500">Rules learned from accepted fix pins appear here automatically.</p>}
        </div>
      </div>
      <button className="btn-primary" onClick={() => onSave(draft)}><Save className="h-3.5 w-3.5" /> Save Style Sheet</button>
    </div>
  );
}

/* ---------------- Release Ops ---------------- */
function ReleasePanel({ cfg, onSave }: { cfg: ReleaseConfig; onSave: (x: ReleaseConfig) => void }) {
  const [draft, setDraft] = useState(cfg);
  const [comment, setComment] = useState("");
  return (
    <div className="space-y-4 text-xs">
      <div className="card grid grid-cols-1 gap-3 md:grid-cols-3">
        <div>
          <label className="mb-1 block text-stone-400">Backlog Target (chapters)</label>
          <input type="number" className="input" value={draft.backlog_target_chapters} onChange={(e) => setDraft({ ...draft, backlog_target_chapters: Number(e.target.value) })} />
        </div>
        <div>
          <label className="mb-1 block text-stone-400">Release Cadence (days)</label>
          <input type="number" className="input" value={draft.cadence_days} onChange={(e) => setDraft({ ...draft, cadence_days: Number(e.target.value) })} />
        </div>
        <div>
          <label className="mb-1 block text-stone-400">Safe Retcon Window (chapters)</label>
          <input type="number" className="input" value={draft.safe_retcon_window_chapters} onChange={(e) => setDraft({ ...draft, safe_retcon_window_chapters: Number(e.target.value) })} />
        </div>
      </div>
      <div className="card space-y-2">
        <div className="font-semibold text-stone-200">Beta / Reader Feedback Triage</div>
        <div className="flex gap-2">
          <input className="input" placeholder="Log beta reader note..." value={comment} onChange={(e) => setComment(e.target.value)} />
          <button
            className="btn-secondary shrink-0"
            onClick={() => {
              if (!comment.trim()) return;
              const next = { ...draft, feedback: [{ id: rid("bfb"), source: "reader", comment: comment.trim(), severity: "minor", triaged: false, created_at: new Date().toISOString() }, ...draft.feedback] };
              setDraft(next);
              onSave(next);
              setComment("");
            }}
          >Log</button>
        </div>
        {draft.feedback.map((f) => (
          <div key={f.id} className="flex items-center justify-between rounded bg-stone-950 p-2">
            <span className={f.triaged ? "line-through text-stone-500" : "text-stone-200"}>{f.comment}</span>
            <button className="btn-secondary text-[11px]" onClick={() => { const next = { ...draft, feedback: draft.feedback.map((x) => (x.id === f.id ? { ...x, triaged: !x.triaged } : x)) }; setDraft(next); onSave(next); }}>
              {f.triaged ? "Reopen" : "Mark Triaged"}
            </button>
          </div>
        ))}
      </div>
      <button className="btn-primary" onClick={() => onSave(draft)}><Save className="h-3.5 w-3.5" /> Save Release Ops</button>
    </div>
  );
}

/* ---------------- Notes ---------------- */
function NotesPanel({ notes, onSave }: { notes: NoteItem[]; onSave: (x: NoteItem[]) => void }) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  return (
    <div className="space-y-3">
      <div className="card space-y-2">
        <input className="input" placeholder="Note title..." value={title} onChange={(e) => setTitle(e.target.value)} />
        <textarea className="input h-20" placeholder="Scratchpad note..." value={content} onChange={(e) => setContent(e.target.value)} />
        <button className="btn-primary" onClick={() => { if (!title.trim()) return; onSave([{ id: rid("not"), title, content, tags: [], pinned: false, updated_at: new Date().toISOString() }, ...notes]); setTitle(""); setContent(""); }}>
          <Plus className="h-3.5 w-3.5" /> Save Note
        </button>
      </div>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
        {notes.map((n) => (
          <div key={n.id} className="card space-y-1 text-xs">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-stone-100">{n.title}</div>
              <button aria-label={`Delete note ${n.title}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => onSave(notes.filter((x) => x.id !== n.id))}><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
            <p className="whitespace-pre-wrap text-stone-300">{n.content}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

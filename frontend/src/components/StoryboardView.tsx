import { useEffect, useState } from "react";
import { Plus, AlertTriangle, CheckCircle2, Clock, Sparkles, ArrowRight, BookOpen, PenTool, BarChart3, Library, Pencil, Layers, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { CHAPTER_STATUSES, ChapterCard, ChapterStatus, Character, Storyboard, WorldData } from "../lib/types";
import { ChapterEditorModal } from "./ChapterEditorModal";

interface Props {
  novelId: string;
  novelTitle: string;
  storyboard: Storyboard;
  onUpdate: (sb: Storyboard) => void;
  onOpenChapter: (chapterId: string) => void;
  onNavigate?: (view: "bible" | "audit") => void;
}

export function StoryboardView({ novelId, novelTitle, storyboard, onUpdate, onOpenChapter, onNavigate }: Props) {
  const [showAdd, setShowAdd] = useState(false);
  const [showStructure, setShowStructure] = useState(false);
  const [editingChapter, setEditingChapter] = useState<ChapterCard | null>(null);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [world, setWorld] = useState<WorldData>({ locations: [], edges: [], factions: [], rules: [], items: [] });
  const [newVolTitle, setNewVolTitle] = useState("");
  const [newArcTitle, setNewArcTitle] = useState("");
  const [newArcVolId, setNewArcVolId] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newBrief, setNewBrief] = useState("");
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    api.get<Character[]>(`/novels/${novelId}/modules/characters`).then(setCharacters).catch(() => {});
    api.get<WorldData>(`/novels/${novelId}/modules/world`).then(setWorld).catch(() => {});
  }, [novelId]);

  const saveBoard = async (next: Storyboard) => {
    const saved = await api.put<Storyboard>(`/novels/${novelId}/storyboard`, next);
    onUpdate(saved);
  };

  const addChapter = async () => {
    if (!newTitle.trim()) return;
    setAdding(true);
    try {
      const nextNum = storyboard.chapters.length
        ? Math.max(...storyboard.chapters.map((c) => c.number)) + 1
        : 1;
      const ch: ChapterCard = {
        id: `ch_${Math.random().toString(16).slice(2, 12)}`,
        number: nextNum,
        title: newTitle.trim(),
        status: "brief",
        brief: newBrief.trim(),
        present_character_ids: [],
        mode: "scene",
        tension: 5,
        cliffhanger_tag: "",
        hook_note: "",
        story_day: nextNum - 1,
        story_hour: 0,
        release_order: nextNum,
        word_count: 0,
        regression_status: "untested",
        regression_issues: 0,
        ai_tell_score: 0,
        locked_spans: [],
        scenes: [],
        updated_at: new Date().toISOString(),
      };
      await saveBoard({ ...storyboard, chapters: [...storyboard.chapters, ch] });
      setNewTitle("");
      setNewBrief("");
      setShowAdd(false);
    } finally {
      setAdding(false);
    }
  };

  const moveStatus = async (chId: string, status: ChapterStatus) => {
    const chapters = storyboard.chapters.map((c) => (c.id === chId ? { ...c, status } : c));
    await saveBoard({ ...storyboard, chapters });
  };

  const sortedChapters = [...storyboard.chapters].sort((a, b) => a.number - b.number);
  const totalWords = sortedChapters.reduce((acc, c) => acc + c.word_count, 0);
  const draftedCount = sortedChapters.filter((c) => c.word_count > 0).length;
  const approvedCount = sortedChapters.filter((c) =>
    ["approved", "backlog", "published"].includes(c.status)
  ).length;
  const nextToWrite = sortedChapters.find((c) => c.word_count === 0) || sortedChapters[0];

  const activeColumns = CHAPTER_STATUSES.filter((col) => {
    // Keep the board calm: always show core 4 stages + any non-empty stage
    if (["brief", "drafting", "in_review", "approved"].includes(col.key)) return true;
    return sortedChapters.some((c) => c.status === col.key);
  });

  return (
    <div className="space-y-5">
      {/* Calm Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-stone-100">{novelTitle}</h1>
          <p className="text-xs text-stone-400">
            {sortedChapters.length} chapter(s) · {totalWords.toLocaleString()} words · {approvedCount} approved
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" onClick={() => setShowStructure((v) => !v)}>
            <Layers className="h-3.5 w-3.5" /> Volumes &amp; Arcs
          </button>
          <button className="btn-secondary" onClick={() => setShowAdd(!showAdd)}>
            <Plus className="h-3.5 w-3.5" /> New Chapter
          </button>
          {nextToWrite && (
            <button className="btn-primary" onClick={() => onOpenChapter(nextToWrite.id)}>
              <PenTool className="h-3.5 w-3.5" />
              {nextToWrite.word_count === 0 ? `Write Ch ${nextToWrite.number}` : `Continue Ch ${nextToWrite.number}`}
            </button>
          )}
        </div>
      </div>

      {/* Guided 4-Step Director Flow Strip */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <button
          onClick={() => onNavigate?.("bible")}
          className="card flex items-start gap-3 text-left transition-colors hover:border-amber-500/60"
        >
          <div className="rounded-md bg-amber-600/20 p-2 text-amber-400">
            <Library className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">Step 1</div>
            <div className="text-sm font-semibold text-stone-100">World &amp; Cast</div>
            <div className="text-[11px] text-stone-400">World, personas &amp; rules</div>
          </div>
        </button>

        <div className="card flex items-start gap-3 border-amber-500/40 text-left">
          <div className="rounded-md bg-amber-600/20 p-2 text-amber-400">
            <BookOpen className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-400">Step 2 · Here</div>
            <div className="text-sm font-semibold text-stone-100">Story &amp; Chapters</div>
            <div className="text-[11px] text-stone-400">{sortedChapters.length} chapter(s) planned</div>
          </div>
        </div>

        <button
          onClick={() => nextToWrite && onOpenChapter(nextToWrite.id)}
          className="card flex items-start gap-3 text-left transition-colors hover:border-amber-500/60"
        >
          <div className="rounded-md bg-amber-600/20 p-2 text-amber-400">
            <PenTool className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">Step 3</div>
            <div className="text-sm font-semibold text-stone-100">Write Together</div>
            <div className="text-[11px] text-stone-400">{draftedCount}/{sortedChapters.length} drafted</div>
          </div>
        </button>

        <button
          onClick={() => onNavigate?.("audit")}
          className="card flex items-start gap-3 text-left transition-colors hover:border-amber-500/60"
        >
          <div className="rounded-md bg-amber-600/20 p-2 text-amber-400">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">Step 4</div>
            <div className="text-sm font-semibold text-stone-100">Check &amp; Export</div>
            <div className="text-[11px] text-stone-400">Audit, EPUB, MD &amp; DPO</div>
          </div>
        </button>
      </div>

      {/* Collapsible Volumes & Arcs Structure Panel */}
      {showStructure && (
        <div className="card grid grid-cols-1 gap-4 border-amber-500/40 text-xs md:grid-cols-2">
          <div className="space-y-2">
            <div className="font-semibold text-stone-200">Volumes ({storyboard.volumes.length})</div>
            <div className="flex gap-2">
              <input
                className="input"
                placeholder="New volume title..."
                value={newVolTitle}
                onChange={(e) => setNewVolTitle(e.target.value)}
              />
              <button
                className="btn-secondary shrink-0"
                onClick={async () => {
                  if (!newVolTitle.trim()) return;
                  await saveBoard({
                    ...storyboard,
                    volumes: [
                      ...storyboard.volumes,
                      {
                        id: `vol_${Math.random().toString(16).slice(2, 10)}`,
                        title: newVolTitle.trim(),
                        summary: "",
                        order: storyboard.volumes.length,
                      },
                    ],
                  });
                  setNewVolTitle("");
                }}
              >
                Add
              </button>
            </div>
            {storyboard.volumes.map((v) => (
              <div key={v.id} className="flex items-center justify-between rounded bg-stone-950 px-2.5 py-1.5">
                <span className="font-medium text-stone-200">{v.title}</span>
                <button
                  aria-label={`Delete volume ${v.title}`}
                  className="text-stone-500 hover:text-red-400"
                  onClick={() =>
                    saveBoard({
                      ...storyboard,
                      volumes: storyboard.volumes.filter((x) => x.id !== v.id),
                    })
                  }
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
          <div className="space-y-2">
            <div className="font-semibold text-stone-200">Arcs ({storyboard.arcs.length})</div>
            <div className="flex flex-wrap gap-2">
              <input
                className="input flex-1"
                placeholder="New arc title..."
                value={newArcTitle}
                onChange={(e) => setNewArcTitle(e.target.value)}
              />
              {storyboard.volumes.length > 0 && (
                <select
                  className="input w-36"
                  value={newArcVolId}
                  onChange={(e) => setNewArcVolId(e.target.value)}
                >
                  <option value="">No volume</option>
                  {storyboard.volumes.map((v) => (
                    <option key={v.id} value={v.id}>{v.title}</option>
                  ))}
                </select>
              )}
              <button
                className="btn-secondary shrink-0"
                onClick={async () => {
                  if (!newArcTitle.trim()) return;
                  await saveBoard({
                    ...storyboard,
                    arcs: [
                      ...storyboard.arcs,
                      {
                        id: `arc_${Math.random().toString(16).slice(2, 10)}`,
                        volume_id: newArcVolId || null,
                        title: newArcTitle.trim(),
                        summary: "",
                        order: storyboard.arcs.length,
                      },
                    ],
                  });
                  setNewArcTitle("");
                }}
              >
                Add
              </button>
            </div>
            {storyboard.arcs.map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded bg-stone-950 px-2.5 py-1.5">
                <span className="font-medium text-stone-200">{a.title}</span>
                <button
                  aria-label={`Delete arc ${a.title}`}
                  className="text-stone-500 hover:text-red-400"
                  onClick={() =>
                    saveBoard({
                      ...storyboard,
                      arcs: storyboard.arcs.filter((x) => x.id !== a.id),
                    })
                  }
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Collapsible New Chapter Form */}
      {showAdd && (
        <div className="card flex flex-wrap items-center gap-2 border-amber-500/50">
          <input
            className="input flex-1 min-w-[200px]"
            placeholder="Chapter title..."
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && addChapter()}
          />
          <input
            className="input flex-[2] min-w-[240px]"
            placeholder="Short brief (what happens & how it ends)..."
            value={newBrief}
            onChange={(e) => setNewBrief(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && addChapter()}
          />
          <button className="btn-primary" onClick={addChapter} disabled={adding}>
            Create Chapter
          </button>
          <button className="btn-ghost" onClick={() => setShowAdd(false)}>
            Cancel
          </button>
        </div>
      )}

      {/* Compact Tension Curve */}
      {sortedChapters.length > 0 && (
        <div className="card py-3">
          <div className="mb-2 flex items-center justify-between text-[11px] text-stone-400">
            <span className="font-medium">Arc Tension Curve (click any bar to write)</span>
            <span>{totalWords.toLocaleString()} words total</span>
          </div>
          <div className="flex h-12 items-end gap-2">
            {sortedChapters.map((ch) => (
              <button
                key={ch.id}
                onClick={() => onOpenChapter(ch.id)}
                title={`Ch ${ch.number}: ${ch.title} — Tension ${ch.tension}/10`}
                className="group flex flex-1 flex-col items-center gap-1"
              >
                <div
                  className="w-full rounded-t bg-amber-500/70 transition-colors group-hover:bg-amber-400"
                  style={{ height: `${Math.max(8, ch.tension * 3.5)}px` }}
                />
                <span className="text-[10px] text-stone-500 group-hover:text-stone-100">Ch {ch.number}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Clean Kanban Status Board */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
        {activeColumns.map((col) => {
          const items = sortedChapters.filter((c) => c.status === col.key);
          return (
            <div key={col.key} className="min-h-[240px] rounded-lg border border-stone-800/80 bg-stone-900/60 p-3">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                  {col.label}
                </span>
                <span className="badge bg-stone-800 text-stone-300">{items.length}</span>
              </div>
              <div className="space-y-2.5">
                {items.map((ch) => (
                  <div
                    key={ch.id}
                    className="rounded-md border border-stone-800 bg-stone-950 p-3 shadow-sm transition-colors hover:border-amber-500/60"
                  >
                    <button
                      onClick={() => onOpenChapter(ch.id)}
                      className="flex w-full items-start justify-between text-left"
                    >
                      <div>
                        <div className="text-[11px] font-semibold text-amber-400">Chapter {ch.number}</div>
                        <div className="text-sm font-semibold text-stone-100">{ch.title}</div>
                      </div>
                      <ArrowRight className="mt-1 h-3.5 w-3.5 shrink-0 text-stone-500" />
                    </button>
                    {ch.brief && (
                      <p className="mt-1.5 line-clamp-2 text-[11px] text-stone-400">{ch.brief}</p>
                    )}
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                      <span className="badge bg-stone-800 text-stone-300">{ch.word_count}w</span>
                      <span className="badge bg-stone-800 text-amber-300">T{ch.tension}</span>
                      {ch.regression_status === "pass" && (
                        <span className="badge bg-emerald-950 text-emerald-300">
                          <CheckCircle2 className="mr-1 h-2.5 w-2.5" /> Pass
                        </span>
                      )}
                      {ch.regression_status === "fail" && (
                        <span className="badge bg-red-950 text-red-300">
                          <AlertTriangle className="mr-1 h-2.5 w-2.5" /> {ch.regression_issues}
                        </span>
                      )}
                      {ch.regression_status === "warn" && (
                        <span className="badge bg-yellow-950 text-yellow-300">
                          <Clock className="mr-1 h-2.5 w-2.5" /> {ch.regression_issues}
                        </span>
                      )}
                      {ch.ai_tell_score > 0 && (
                        <span
                          className={`badge ${
                            ch.ai_tell_score > 30
                              ? "bg-red-950 text-red-300"
                              : "bg-stone-800 text-stone-400"
                          }`}
                        >
                          <Sparkles className="mr-1 h-2.5 w-2.5" /> AI {ch.ai_tell_score}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center gap-1.5 border-t border-stone-800/70 pt-2">
                      <select
                        aria-label={`Move chapter ${ch.number} status`}
                        className="flex-1 rounded bg-stone-900 px-1.5 py-1 text-[11px] text-stone-300 focus:outline-none"
                        value={ch.status}
                        onChange={(e) => moveStatus(ch.id, e.target.value as ChapterStatus)}
                      >
                        {CHAPTER_STATUSES.map((s) => (
                          <option key={s.key} value={s.key}>
                            Move → {s.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        aria-label={`Edit chapter ${ch.number} metadata`}
                        title="Edit brief, POV, location, cast & scenes"
                        className="rounded bg-stone-900 p-1 text-stone-400 hover:text-amber-400"
                        onClick={() => setEditingChapter(ch)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
                {items.length === 0 && (
                  <div className="py-8 text-center text-[11px] text-stone-500">Drop or move chapters here</div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {editingChapter && (
        <ChapterEditorModal
          chapter={editingChapter}
          storyboard={storyboard}
          characters={characters}
          locations={world.locations}
          onSave={async (updated) => {
            await saveBoard({
              ...storyboard,
              chapters: storyboard.chapters.map((c) => (c.id === updated.id ? updated : c)),
            });
          }}
          onDelete={async (chId) => {
            await saveBoard({
              ...storyboard,
              chapters: storyboard.chapters.filter((c) => c.id !== chId),
            });
          }}
          onClose={() => setEditingChapter(null)}
        />
      )}
    </div>
  );
}

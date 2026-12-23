import { useState } from "react";
import { Plus, AlertTriangle, CheckCircle2, Clock, Sparkles, ArrowRight } from "lucide-react";
import { api } from "../lib/api";
import { CHAPTER_STATUSES, ChapterCard, ChapterStatus, Storyboard } from "../lib/types";

interface Props {
  novelId: string;
  storyboard: Storyboard;
  onUpdate: (sb: Storyboard) => void;
  onOpenChapter: (chapterId: string) => void;
}

export function StoryboardView({ novelId, storyboard, onUpdate, onOpenChapter }: Props) {
  const [newTitle, setNewTitle] = useState("");
  const [newBrief, setNewBrief] = useState("");
  const [adding, setAdding] = useState(false);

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
    } finally {
      setAdding(false);
    }
  };

  const moveStatus = async (chId: string, status: ChapterStatus) => {
    const chapters = storyboard.chapters.map((c) => (c.id === chId ? { ...c, status } : c));
    await saveBoard({ ...storyboard, chapters });
  };

  const sortedChapters = [...storyboard.chapters].sort((a, b) => a.number - b.number);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-stone-100">Storyboard</h2>
          <p className="text-xs text-stone-400">
            Track every chapter from Brief through Published with live regression and AI-tell badges.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            className="input w-48"
            placeholder="Chapter title..."
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && addChapter()}
          />
          <input
            className="input w-64"
            placeholder="Short brief (optional)..."
            value={newBrief}
            onChange={(e) => setNewBrief(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && addChapter()}
          />
          <button className="btn-primary" onClick={addChapter} disabled={adding}>
            <Plus className="h-3.5 w-3.5" /> Add Chapter
          </button>
        </div>
      </div>

      {/* Tension Curve Strip */}
      {sortedChapters.length > 0 && (
        <div className="card">
          <div className="mb-2 flex items-center justify-between text-xs text-stone-400">
            <span>Tension Curve (1–10)</span>
            <span>{sortedChapters.reduce((acc, c) => acc + c.word_count, 0).toLocaleString()} total words</span>
          </div>
          <div className="flex h-16 items-end gap-1.5">
            {sortedChapters.map((ch) => (
              <button
                key={ch.id}
                onClick={() => onOpenChapter(ch.id)}
                title={`Ch ${ch.number}: ${ch.title} — Tension ${ch.tension}/10`}
                className="group flex flex-1 flex-col items-center gap-1"
              >
                <div
                  className="w-full rounded-t bg-amber-500/70 transition-colors group-hover:bg-amber-400"
                  style={{ height: `${Math.max(12, ch.tension * 5)}px` }}
                />
                <span className="text-[10px] text-stone-500 group-hover:text-stone-200">{ch.number}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Kanban Status Columns */}
      <div className="grid grid-cols-1 gap-3 overflow-x-auto pb-4 md:grid-cols-2 lg:grid-cols-4">
        {CHAPTER_STATUSES.map((col) => {
          const items = sortedChapters.filter((c) => c.status === col.key);
          return (
            <div key={col.key} className="min-h-[220px] rounded-lg border border-stone-800/80 bg-stone-900/40 p-3">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                  {col.label}
                </span>
                <span className="badge bg-stone-800 text-stone-300">{items.length}</span>
              </div>
              <div className="space-y-2.5">
                {items.map((ch) => (
                  <div
                    key={ch.id}
                    className="rounded-md border border-stone-800 bg-stone-950/90 p-3 transition-colors hover:border-amber-600/60"
                  >
                    <button
                      onClick={() => onOpenChapter(ch.id)}
                      className="flex w-full items-start justify-between text-left"
                    >
                      <div>
                        <div className="text-[11px] font-medium text-amber-400">Ch {ch.number}</div>
                        <div className="text-sm font-medium text-stone-100">{ch.title}</div>
                      </div>
                      <ArrowRight className="mt-1 h-3.5 w-3.5 shrink-0 text-stone-600" />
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
                    <div className="mt-2 border-t border-stone-800/70 pt-2">
                      <select
                        className="w-full rounded bg-stone-900 px-1.5 py-1 text-[11px] text-stone-300 focus:outline-none"
                        value={ch.status}
                        onChange={(e) => moveStatus(ch.id, e.target.value as ChapterStatus)}
                      >
                        {CHAPTER_STATUSES.map((s) => (
                          <option key={s.key} value={s.key}>
                            Move → {s.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                ))}
                {items.length === 0 && (
                  <div className="py-6 text-center text-[11px] text-stone-600">No chapters</div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

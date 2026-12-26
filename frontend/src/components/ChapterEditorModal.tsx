import { useState } from "react";
import { Lock, Plus, Save, Trash2, X } from "lucide-react";
import { ChapterCard, Character, SceneCard, Storyboard, WorldLocation } from "../lib/types";

interface Props {
  chapter: ChapterCard;
  storyboard: Storyboard;
  characters: Character[];
  locations: WorldLocation[];
  onSave: (updated: ChapterCard) => Promise<void>;
  onDelete: (chapterId: string) => Promise<void>;
  onClose: () => void;
}

const rid = (prefix: string) => `${prefix}_${Math.random().toString(16).slice(2, 10)}`;

export function ChapterEditorModal({
  chapter,
  storyboard,
  characters,
  locations,
  onSave,
  onDelete,
  onClose,
}: Props) {
  const [draft, setDraft] = useState<ChapterCard>(() => ({
    ...chapter,
    present_character_ids: [...chapter.present_character_ids],
    locked_spans: [...chapter.locked_spans],
    scenes: chapter.scenes.map((s) => ({ ...s })),
  }));
  const [newSpan, setNewSpan] = useState("");
  const [newSceneTitle, setNewSceneTitle] = useState("");
  const [saving, setSaving] = useState(false);

  const togglePresent = (cid: string) => {
    setDraft((prev) => ({
      ...prev,
      present_character_ids: prev.present_character_ids.includes(cid)
        ? prev.present_character_ids.filter((id) => id !== cid)
        : [...prev.present_character_ids, cid],
    }));
  };

  const addScene = () => {
    if (!newSceneTitle.trim()) return;
    const scn: SceneCard = {
      id: rid("scn"),
      title: newSceneTitle.trim(),
      summary: "",
      character_ids: [],
      mode: "scene",
      psychic_distance: 3,
      tension: draft.tension,
      goal: "",
      conflict: "",
      disaster_or_outcome: "",
      word_count: 0,
      order: draft.scenes.length,
    };
    setDraft((prev) => ({ ...prev, scenes: [...prev.scenes, scn] }));
    setNewSceneTitle("");
  };

  const updateScene = (idx: number, patch: Partial<SceneCard>) => {
    setDraft((prev) => ({
      ...prev,
      scenes: prev.scenes.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSave({ ...draft, updated_at: new Date().toISOString() });
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
      onKeyDown={(e) => e.key === "Escape" && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Edit Chapter ${chapter.number}`}
        className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-stone-700 bg-stone-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-stone-800 px-5 py-3.5">
          <div>
            <h3 className="text-base font-semibold text-stone-100">
              Edit Chapter {draft.number} Metadata &amp; Scenes
            </h3>
            <p className="text-[11px] text-stone-400">
              Powers Lorebook triggers, travel-time checks, knowledge-leak guards, and drafting prompts.
            </p>
          </div>
          <button className="btn-ghost p-1.5" aria-label="Close chapter editor" onClick={onClose}>
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
          {/* Core Identity */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Number</span>
              <input
                type="number"
                className="input"
                value={draft.number}
                onChange={(e) => setDraft({ ...draft, number: Number(e.target.value) })}
              />
            </label>
            <label className="block space-y-1 sm:col-span-3">
              <span className="text-[11px] text-stone-400">Title</span>
              <input
                className="input"
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </label>
          </div>

          <label className="block space-y-1">
            <span className="text-[11px] text-stone-400">Chapter Brief</span>
            <textarea
              rows={3}
              className="input font-serif text-[13px] leading-relaxed"
              placeholder="What happens in this chapter and how does it end?"
              value={draft.brief}
              onChange={(e) => setDraft({ ...draft, brief: e.target.value })}
            />
          </label>

          {/* Structure & Craft */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Mode</span>
              <select
                className="input"
                value={draft.mode}
                onChange={(e) => setDraft({ ...draft, mode: e.target.value as ChapterCard["mode"] })}
              >
                <option value="scene">Scene</option>
                <option value="sequel">Sequel</option>
                <option value="hybrid">Hybrid</option>
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Tension ({draft.tension}/10)</span>
              <input
                type="range"
                min={1}
                max={10}
                className="mt-2 w-full accent-amber-500"
                value={draft.tension}
                onChange={(e) => setDraft({ ...draft, tension: Number(e.target.value) })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Story Day</span>
              <input
                type="number"
                step="0.5"
                className="input"
                value={draft.story_day}
                onChange={(e) => setDraft({ ...draft, story_day: Number(e.target.value) })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Story Hour</span>
              <input
                type="number"
                step="1"
                className="input"
                value={draft.story_hour}
                onChange={(e) => setDraft({ ...draft, story_hour: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Cliffhanger Tag</span>
              <input
                className="input"
                placeholder="e.g. reversal, reveal, near_capture"
                value={draft.cliffhanger_tag}
                onChange={(e) => setDraft({ ...draft, cliffhanger_tag: e.target.value })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Opening Hook Note</span>
              <input
                className="input"
                placeholder="First 300 words hook beat..."
                value={draft.hook_note}
                onChange={(e) => setDraft({ ...draft, hook_note: e.target.value })}
              />
            </label>
          </div>

          {/* Volume / Arc / POV / Location */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">POV Character</span>
              <select
                className="input"
                value={draft.pov_character_id || ""}
                onChange={(e) => setDraft({ ...draft, pov_character_id: e.target.value || null })}
              >
                <option value="">None / Unassigned</option>
                {characters.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Primary Location</span>
              <select
                className="input"
                value={draft.location_id || ""}
                onChange={(e) => setDraft({ ...draft, location_id: e.target.value || null })}
              >
                <option value="">None / Unassigned</option>
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Volume</span>
              <select
                className="input"
                value={draft.volume_id || ""}
                onChange={(e) => setDraft({ ...draft, volume_id: e.target.value || null })}
              >
                <option value="">No volume</option>
                {storyboard.volumes.map((v) => (
                  <option key={v.id} value={v.id}>{v.title}</option>
                ))}
              </select>
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] text-stone-400">Arc</span>
              <select
                className="input"
                value={draft.arc_id || ""}
                onChange={(e) => setDraft({ ...draft, arc_id: e.target.value || null })}
              >
                <option value="">No arc</option>
                {storyboard.arcs.map((a) => (
                  <option key={a.id} value={a.id}>{a.title}</option>
                ))}
              </select>
            </label>
          </div>

          {/* Present Cast */}
          {characters.length > 0 && (
            <div className="space-y-1.5">
              <span className="text-[11px] text-stone-400">Characters Present in Chapter</span>
              <div className="flex flex-wrap gap-1.5">
                {characters.map((c) => {
                  const active = draft.present_character_ids.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => togglePresent(c.id)}
                      className={`badge cursor-pointer transition-colors ${
                        active ? "bg-amber-600/20 text-amber-400" : "bg-stone-800 text-stone-400"
                      }`}
                    >
                      {active ? "✓ " : ""}{c.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Locked Spans */}
          <div className="space-y-1.5 rounded-lg border border-stone-800 bg-stone-950 p-3">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-stone-300">
              <Lock className="h-3 w-3 text-amber-400" /> Locked Phrases (preserved during auto-repair)
            </div>
            <div className="flex gap-2">
              <input
                className="input text-xs"
                placeholder="Exact phrase to preserve verbatim..."
                value={newSpan}
                onChange={(e) => setNewSpan(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && newSpan.trim()) {
                    setDraft({ ...draft, locked_spans: [...draft.locked_spans, newSpan.trim()] });
                    setNewSpan("");
                  }
                }}
              />
              <button
                type="button"
                className="btn-secondary shrink-0"
                onClick={() => {
                  if (!newSpan.trim()) return;
                  setDraft({ ...draft, locked_spans: [...draft.locked_spans, newSpan.trim()] });
                  setNewSpan("");
                }}
              >
                Lock
              </button>
            </div>
            {draft.locked_spans.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {draft.locked_spans.map((sp, i) => (
                  <span key={i} className="badge gap-1 bg-stone-800 text-stone-200">
                    &ldquo;{sp}&rdquo;
                    <button
                      type="button"
                      className="text-stone-400 hover:text-red-400"
                      onClick={() =>
                        setDraft({
                          ...draft,
                          locked_spans: draft.locked_spans.filter((_, idx) => idx !== i),
                        })
                      }
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Scene Breakdown */}
          <div className="space-y-2 rounded-lg border border-stone-800 bg-stone-950 p-3">
            <div className="text-[11px] font-semibold text-stone-300">
              Scenes ({draft.scenes.length})
            </div>
            <div className="flex gap-2">
              <input
                className="input text-xs"
                placeholder="New scene title..."
                value={newSceneTitle}
                onChange={(e) => setNewSceneTitle(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && addScene()}
              />
              <button type="button" className="btn-secondary shrink-0" onClick={addScene}>
                <Plus className="h-3.5 w-3.5" /> Add Scene
              </button>
            </div>
            {draft.scenes.map((scn, idx) => (
              <div key={scn.id} className="space-y-1.5 rounded border border-stone-800 bg-stone-900 p-2.5">
                <div className="flex items-center gap-2">
                  <input
                    className="input py-1 text-xs font-semibold"
                    value={scn.title}
                    onChange={(e) => updateScene(idx, { title: e.target.value })}
                  />
                  <select
                    className="input w-24 py-1 text-[11px]"
                    value={scn.mode}
                    onChange={(e) => updateScene(idx, { mode: e.target.value as SceneCard["mode"] })}
                  >
                    <option value="scene">Scene</option>
                    <option value="sequel">Sequel</option>
                    <option value="hybrid">Hybrid</option>
                  </select>
                  <button
                    type="button"
                    aria-label="Delete scene"
                    className="btn-ghost p-1.5 text-stone-500 hover:text-red-400"
                    onClick={() =>
                      setDraft({ ...draft, scenes: draft.scenes.filter((_, i) => i !== idx) })
                    }
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-3">
                  <input
                    className="input py-1 text-[11px]"
                    placeholder="Goal..."
                    value={scn.goal}
                    onChange={(e) => updateScene(idx, { goal: e.target.value })}
                  />
                  <input
                    className="input py-1 text-[11px]"
                    placeholder="Conflict..."
                    value={scn.conflict}
                    onChange={(e) => updateScene(idx, { conflict: e.target.value })}
                  />
                  <input
                    className="input py-1 text-[11px]"
                    placeholder="Outcome / disaster..."
                    value={scn.disaster_or_outcome}
                    onChange={(e) => updateScene(idx, { disaster_or_outcome: e.target.value })}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-stone-800 px-5 py-3">
          <button
            type="button"
            className="btn-danger"
            onClick={async () => {
              await onDelete(chapter.id);
              onClose();
            }}
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete Chapter
          </button>
          <div className="flex gap-2">
            <button type="button" className="btn-ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="button" className="btn-primary" disabled={saving} onClick={handleSave}>
              <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Chapter"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

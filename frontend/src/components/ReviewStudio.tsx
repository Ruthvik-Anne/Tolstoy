import { useCallback, useEffect, useState } from "react";
import {
  Save,
  Send,
  Sparkles,
  History,
  ShieldCheck,
  X,
  RotateCcw,
} from "lucide-react";
import { api } from "../lib/api";
import {
  AiTellResult,
  ChapterCard,
  ChapterSnapshot,
  ContextPacket,
  RegressionIssue,
} from "../lib/types";

interface Props {
  novelId: string;
  chapterId: string;
  chapters?: { id: string; number: number; title: string }[];
  onSelectChapter?: (id: string) => void;
  onChapterSaved: () => void;
}

interface ChatMsg {
  role: "ai" | "user";
  text: string;
}

export function ReviewStudio({ novelId, chapterId, chapters = [], onSelectChapter, onChapterSaved }: Props) {
  const [chapter, setChapter] = useState<ChapterCard | null>(null);
  const [prose, setProse] = useState("");
  const [snapshots, setSnapshots] = useState<ChapterSnapshot[]>([]);
  const [aiTells, setAiTells] = useState<AiTellResult | null>(null);
  const [regIssues, setRegIssues] = useState<RegressionIssue[]>([]);
  const [contextPacket, setContextPacket] = useState<ContextPacket | null>(null);
  const [pluginFindings, setPluginFindings] = useState<
    { plugin_name: string; rule_name: string; severity: string; message: string }[]
  >([]);

  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "ai",
      text: "Tell me what happens in this chapter or ask me to draft, rewrite, or tighten any scene. I'll update the manuscript on the right.",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [showDrawer, setShowDrawer] = useState<null | "checks" | "snaps">(null);
  const [diffText, setDiffText] = useState("");

  const load = useCallback(async () => {
    const data = await api.get<{
      chapter: ChapterCard;
      prose: string;
      snapshots: ChapterSnapshot[];
      ai_tells: AiTellResult;
      plugin_findings?: { plugin_name: string; rule_name: string; severity: string; message: string }[];
    }>(`/novels/${novelId}/chapters/${chapterId}`);
    setChapter(data.chapter);
    setProse(data.prose);
    setSnapshots(data.snapshots);
    setAiTells(data.ai_tells);
    setPluginFindings(data.plugin_findings || []);

    const [ctx, issues] = await Promise.all([
      api.get<ContextPacket>(`/novels/${novelId}/engines/context/${chapterId}`),
      api.post<RegressionIssue[]>(`/novels/${novelId}/engines/regression?chapter_id=${chapterId}`),
    ]);
    setContextPacket(ctx);
    setRegIssues(issues);
  }, [novelId, chapterId]);

  useEffect(() => {
    load().catch((e) => setStatusMsg(e.message));
  }, [load]);

  const sendChat = async (textOverride?: string) => {
    const msg = (textOverride ?? chatInput).trim();
    if (!msg || busy) return;
    if (!textOverride) setChatInput("");
    setMessages((prev) => [...prev, { role: "user", text: msg }]);
    setBusy(true);
    setStatusMsg("Writing...");
    try {
      const res = await api.post<{
        reply: string;
        draft: string | null;
        word_count: number;
        model: string;
        cost_usd: number;
      }>(`/novels/${novelId}/ai/chat/${chapterId}`, {
        message: msg,
        history: messages.slice(-6),
        prose,
      });
      setMessages((prev) => [...prev, { role: "ai", text: res.reply }]);
      if (res.draft) {
        setProse(res.draft);
        setStatusMsg(`Updated manuscript (${res.word_count}w) via ${res.model}.`);
        onChapterSaved();
      } else {
        setStatusMsg("");
      }
    } catch (e) {
      const err = e instanceof Error ? e.message : "Could not reach AI provider.";
      setMessages((prev) => [
        ...prev,
        {
          role: "ai",
          text: `${err}\n\nTip: Open AI & Settings to connect Ollama or OpenCode Go and click Test Connection.`,
        },
      ]);
      setStatusMsg(err);
    } finally {
      setBusy(false);
    }
  };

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
      setStatusMsg(`Saved (${res.word_count}w)${createSnap ? " + Snapshot" : ""}.`);
      onChapterSaved();
      if (createSnap) await load();
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };

  const words = prose.trim() ? prose.trim().split(/\s+/).length : 0;

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col gap-3">
      {/* Minimal Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-800 bg-stone-900 px-4 py-2">
        <div className="flex min-w-0 items-center gap-2">
          {chapters.length > 1 && onSelectChapter ? (
            <select
              aria-label="Select chapter"
              className="input w-auto max-w-[220px] py-1 text-xs font-semibold"
              value={chapterId}
              onChange={(e) => onSelectChapter(e.target.value)}
            >
              {[...chapters]
                .sort((a, b) => a.number - b.number)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    Ch {c.number}: {c.title}
                  </option>
                ))}
            </select>
          ) : (
            <>
              <span className="text-xs font-semibold text-amber-400">
                Ch {chapter?.number ?? "—"}
              </span>
              <h1 className="truncate text-sm font-semibold text-stone-100">
                {chapter?.title ?? "Loading..."}
              </h1>
            </>
          )}
          <span className="badge bg-stone-800 text-stone-300 tabular-nums">{words}w</span>
          {aiTells && (
            <span
              className={`badge ${
                aiTells.score > 30 ? "bg-red-950 text-red-300" : "bg-emerald-950 text-emerald-300"
              }`}
            >
              AI {aiTells.score}
            </span>
          )}
          {statusMsg && (
            <span className="hidden truncate text-[11px] text-amber-400 lg:inline">
              · {statusMsg}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            className="btn-secondary"
            onClick={() => setShowDrawer(showDrawer === "checks" ? null : "checks")}
          >
            <ShieldCheck className="h-3.5 w-3.5" /> Checks
          </button>
          <button
            className="btn-secondary hidden sm:inline-flex"
            onClick={() => setShowDrawer(showDrawer === "snaps" ? null : "snaps")}
          >
            <History className="h-3.5 w-3.5" /> History
          </button>
          <button className="btn-secondary" onClick={() => handleSave(true)} disabled={busy}>
            Snapshot
          </button>
          <button className="btn-primary" onClick={() => handleSave(false)} disabled={busy}>
            <Save className="h-3.5 w-3.5" /> Save
          </button>
        </div>
      </div>

      {/* Main Split: Chat on Left | Live Manuscript on Right */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        {/* LEFT: Director Chat */}
        <section className="flex min-h-0 flex-col rounded-lg border border-stone-800 bg-stone-900 lg:col-span-5">
          <div className="flex items-center gap-2 border-b border-stone-800 px-3.5 py-2 text-xs font-semibold text-stone-200">
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            AI Co-Author Chat
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
            {messages.map((m, i) => (
              <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[90%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                    m.role === "user"
                      ? "bg-amber-600/20 text-stone-100"
                      : "border border-stone-800 bg-stone-950 text-stone-200"
                  }`}
                >
                  {m.text}
                </div>
              </div>
            ))}
          </div>

          {/* Starter Quick Prompts */}
          <div className="flex flex-wrap gap-1.5 border-t border-stone-800/70 px-3 pt-2.5">
            {[
              "Draft this chapter from the brief",
              "Sharpen dialogue & subtext",
              "Cut AI clichés & tighten pacing",
            ].map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={busy}
                onClick={() => sendChat(prompt)}
                className="badge cursor-pointer bg-stone-800 text-stone-300 transition-colors hover:bg-stone-700"
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Composer */}
          <div className="flex items-end gap-2 p-3">
            <label className="sr-only" htmlFor="studio-chat-input">Chat with AI co-author</label>
            <textarea
              id="studio-chat-input"
              rows={2}
              className="input flex-1 resize-none text-xs"
              placeholder="Tell AI what to draft or revise..."
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendChat();
                }
              }}
            />
            <button
              className="btn-primary shrink-0 p-2.5"
              onClick={() => sendChat()}
              disabled={busy || !chatInput.trim()}
              aria-label="Send chat message"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
        </section>

        {/* RIGHT: Live Manuscript Page */}
        <section className="relative flex min-h-0 flex-col rounded-lg border border-stone-800 bg-stone-900 lg:col-span-7">
          <textarea
            aria-label="Chapter prose editor"
            className="h-full w-full resize-none bg-transparent p-6 font-serif text-[16px] leading-8 text-stone-100 placeholder-stone-500 focus:outline-none md:p-8"
            placeholder="Your chapter lives here — chat on the left to draft, or write directly..."
            value={prose}
            onChange={(e) => setProse(e.target.value)}
          />

          {/* Slide-over Checks / History Drawer */}
          {showDrawer && (
            <div className="absolute inset-y-0 right-0 z-10 flex w-80 max-w-full flex-col border-l border-stone-800 bg-stone-900 shadow-xl">
              <div className="flex items-center justify-between border-b border-stone-800 px-3.5 py-2.5 text-xs font-semibold text-stone-100">
                <span>{showDrawer === "checks" ? "Checks & Context" : "Chapter History"}</span>
                <button className="btn-ghost p-1.5" aria-label="Close panel" onClick={() => setShowDrawer(null)}>
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
                {showDrawer === "checks" ? (
                  <>
                    <div className="rounded border border-stone-800 bg-stone-950 p-2.5">
                      <div className="flex justify-between font-medium text-stone-200">
                        <span>Regression Tests</span>
                        <span className={regIssues.length ? "text-red-300" : "text-emerald-400"}>
                          {regIssues.length ? `${regIssues.length} issue(s)` : "All pass"}
                        </span>
                      </div>
                      {regIssues.map((iss, i) => (
                        <div key={i} className="mt-2 rounded bg-red-950 p-2 text-[11px] text-red-200">
                          <strong>{iss.test_name}:</strong> {iss.message}
                        </div>
                      ))}
                    </div>
                    <div className="rounded border border-stone-800 bg-stone-950 p-2.5">
                      <div className="flex justify-between font-medium text-stone-200">
                        <span>AI-Tell Score</span>
                        <span className="text-amber-400">{aiTells?.score ?? 0}/100</span>
                      </div>
                      {(aiTells?.findings || []).map((f, i) => (
                        <div key={i} className="mt-1.5 text-[11px] text-stone-400">
                          • {f.message}
                        </div>
                      ))}
                    </div>
                    {pluginFindings.length > 0 && (
                      <div className="rounded border border-stone-800 bg-stone-950 p-2.5 space-y-1">
                        <div className="font-medium text-stone-200">Plugin Linters ({pluginFindings.length})</div>
                        {pluginFindings.map((pf, i) => (
                          <div key={i} className="text-[11px] text-stone-400">
                            • [{pf.plugin_name}] {pf.message}
                          </div>
                        ))}
                      </div>
                    )}
                    {contextPacket && (
                      <div className="rounded border border-stone-800 bg-stone-950 p-2.5 text-[11px] text-stone-400">
                        Context: {contextPacket.total_tokens}/{contextPacket.token_budget} tok ({contextPacket.cacheable_tokens} cached)
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    {snapshots.length === 0 && (
                      <p className="text-stone-500">No snapshots yet. Click Snapshot to save a checkpoint.</p>
                    )}
                    {snapshots.map((s) => (
                      <div key={s.id} className="rounded border border-stone-800 bg-stone-950 p-2.5">
                        <div className="flex justify-between font-medium text-stone-200">
                          <span>{s.label}</span>
                          <span className="text-stone-500">{s.word_count}w</span>
                        </div>
                        <div className="mt-2 flex gap-2">
                          <button
                            className="btn-secondary text-[11px]"
                            onClick={async () => {
                              const d = await api.get<{ diff: string }>(`/novels/${novelId}/chapters/${chapterId}/snapshots/${s.id}/diff`);
                              setDiffText(d.diff || "(No diff)");
                            }}
                          >
                            Diff
                          </button>
                          <button
                            className="btn-secondary text-[11px]"
                            onClick={async () => {
                              const r = await api.post<{ prose: string }>(`/novels/${novelId}/chapters/${chapterId}/snapshots/${s.id}/restore`);
                              setProse(r.prose);
                              await load();
                            }}
                          >
                            <RotateCcw className="h-3 w-3" /> Restore
                          </button>
                        </div>
                      </div>
                    ))}
                    {diffText && (
                      <pre className="overflow-x-auto rounded bg-stone-950 p-2 font-mono text-[10px] text-stone-300">
                        {diffText}
                      </pre>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

import { useState } from "react";
import { ArrowRight, BookOpen, Send, Sparkles, X } from "lucide-react";
import { api } from "../lib/api";

interface ChatMessage {
  role: "ai" | "user";
  text: string;
}

interface Props {
  onCreated: (novelId: string) => void;
  onCancel?: () => void;
}

function buildFallbackTitles(pitch: string): string[] {
  const words = pitch
    .replace(/[^a-zA-Z0-9\s]/g, "")
    .split(/\s+/)
    .filter((w) => w.length > 4 && !["about", "where", "which", "their", "there", "would", "could", "story", "novel", "every", "after", "before", "under", "through"].includes(w.toLowerCase()));
  const a = words[0] ? words[0][0].toUpperCase() + words[0].slice(1).toLowerCase() : "Ashen";
  const b = words[1] ? words[1][0].toUpperCase() + words[1].slice(1).toLowerCase() : "Chronicle";
  return [
    `The ${a} ${b}`,
    `${a} of Quiet Iron`,
    `Ledger of ${b}`,
    `Last ${a}`,
  ];
}

export function NewNovelChat({ onCreated, onCancel }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "ai",
      text: "Explain your world and premise first. I'll suggest titles, ask a couple of clarifying questions, and prepare your world design, characters (persona, backstory, capabilities), and starter chapter outline — then we'll write every chapter together in chat.",
    },
  ]);
  const [input, setInput] = useState("");
  const [stage, setStage] = useState<"pitch" | "answers" | "ready">("pitch");
  const [pitch, setPitch] = useState("");
  const [answers, setAnswers] = useState("");
  const [suggestedTitles, setSuggestedTitles] = useState<string[]>([]);
  const [selectedTitle, setSelectedTitle] = useState("");
  const [detectedGenre, setDetectedGenre] = useState("Web Novel");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleSend = async () => {
    const trimmed = input.trim();
    if (!trimmed || busy) return;
    setError("");
    setMessages((m) => [...m, { role: "user", text: trimmed }]);
    setInput("");

    if (stage === "pitch") {
      setPitch(trimmed);
      setBusy(true);
      try {
        const res = await api.post<{
          suggested_titles?: string[];
          questions?: string[];
          detected_shape?: string;
        }>("/ai/setup/questions", { pitch: trimmed });
        const titles =
          res.suggested_titles && res.suggested_titles.length > 0
            ? res.suggested_titles
            : buildFallbackTitles(trimmed);
        const qs =
          res.questions && res.questions.length > 0
            ? res.questions
            : [
                "What tone should the prose carry (gritty, dry, cozy, mythic, fast thriller)?",
                "What arc fits best (weak-to-strong, OP from Ch 1, flat, anti-hero, ensemble)?",
                "Should this world include an explicit power or magic system?",
              ];
        if (res.detected_shape && res.detected_shape !== "custom") {
          setDetectedGenre(res.detected_shape.replace(/_/g, " "));
        }
        setSuggestedTitles(titles);
        setSelectedTitle(titles[0]);
        setMessages((m) => [
          ...m,
          {
            role: "ai",
            text:
              "Great premise. Here are a few title ideas below — pick one or write your own.\n\nBefore I set up your Story Bible, answer any of these:\n" +
              qs.map((q) => `• ${q}`).join("\n"),
          },
        ]);
        setStage("answers");
      } catch {
        const titles = buildFallbackTitles(trimmed);
        setSuggestedTitles(titles);
        setSelectedTitle(titles[0]);
        setMessages((m) => [
          ...m,
          {
            role: "ai",
            text:
              "I couldn't reach an AI provider yet (you can configure Ollama or OpenCode Go in AI & Settings anytime), so I drafted starter titles below.\n\nReply with any quick details on tone, arc shape, or power system — or jump straight in.",
          },
        ]);
        setStage("answers");
      } finally {
        setBusy(false);
      }
      return;
    }

    if (stage === "answers") {
      setAnswers(trimmed);
      setMessages((m) => [
        ...m,
        {
          role: "ai",
          text: `Got it. Confirm your title below and hit **Create & Open Studio** — I'll initialize the folder, Git history, and Story Bible automatically.`,
        },
      ]);
      setStage("ready");
    }
  };

  const handleCreate = async () => {
    const finalTitle = selectedTitle.trim();
    if (!finalTitle) {
      setError("Pick one of the suggested titles or enter your own.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await api.post<{ id: string }>("/novels", {
        title: finalTitle,
        genre: detectedGenre,
        premise: pitch,
      });
      if (pitch) {
        try {
          await api.post(`/novels/${created.id}/ai/setup/apply`, {
            title: finalTitle,
            pitch,
            answers: answers || "Use best judgment from pitch.",
          });
        } catch {
          // Non-fatal when no live AI provider is running yet
        }
      }
      onCreated(created.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create novel");
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex h-[calc(100vh-4rem)] max-w-3xl flex-col py-2">
      {/* Header */}
      <div className="mb-4 flex items-center justify-between border-b border-stone-800 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg bg-amber-600/20 p-2 text-amber-400">
            <BookOpen className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-stone-100">Start a New Novel</h1>
            <p className="text-xs text-stone-500">Pitch in plain language — AI suggests titles &amp; builds your studio</p>
          </div>
        </div>
        {onCancel && (
          <button
            className="btn-ghost p-2"
            onClick={onCancel}
            aria-label="Close new novel chat"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Conversation Feed */}
      <div className="flex-1 space-y-4 overflow-y-auto pr-1">
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                msg.role === "user"
                  ? "bg-amber-600/20 text-stone-100"
                  : "border border-stone-800 bg-stone-900 text-stone-200"
              }`}
            >
              {msg.role === "ai" && (
                <div className="mb-1 flex items-center gap-1 text-[11px] font-semibold text-amber-400">
                  <Sparkles className="h-3 w-3" /> Story Architect
                </div>
              )}
              {msg.text.replace(/\*\*/g, "")}
            </div>
          </div>
        ))}

        {/* AI Title Picker */}
        {suggestedTitles.length > 0 && (
          <div className="rounded-xl border border-stone-800 bg-stone-900 p-4 space-y-3">
            <div className="text-xs font-semibold text-stone-200">
              AI-Suggested Titles (click to select, or edit below)
            </div>
            <div className="flex flex-wrap gap-2">
              {suggestedTitles.map((title) => {
                const active = selectedTitle === title;
                return (
                  <button
                    key={title}
                    type="button"
                    onClick={() => setSelectedTitle(title)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "border-amber-500 bg-amber-600/20 text-amber-400"
                        : "border-stone-800 bg-stone-950 text-stone-300 hover:border-stone-700"
                    }`}
                  >
                    {title}
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <label className="sr-only" htmlFor="novel-title-input">Novel title</label>
              <input
                id="novel-title-input"
                className="input flex-1 text-sm font-medium"
                placeholder="Or type your own title..."
                value={selectedTitle}
                onChange={(e) => setSelectedTitle(e.target.value)}
              />
              <button
                className="btn-primary px-4 py-2 text-xs font-semibold"
                onClick={handleCreate}
                disabled={busy || !selectedTitle.trim()}
              >
                {busy ? "Creating..." : "Create & Open Studio"}
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
            {error && <div className="text-xs text-red-300">{error}</div>}
          </div>
        )}
      </div>

      {/* Chat Composer */}
      {stage !== "ready" && (
        <div className="mt-4 flex items-end gap-2 rounded-xl border border-stone-800 bg-stone-900 p-2.5">
          <label className="sr-only" htmlFor="novel-chat-input">Message Story Architect</label>
          <textarea
            id="novel-chat-input"
            rows={2}
            className="flex-1 resize-none bg-transparent px-2 py-1 text-sm text-stone-100 placeholder-stone-500 focus-visible:outline-none"
            placeholder={
              stage === "pitch"
                ? "e.g. A disgraced archivist discovers the city's ledger seals rewrite memory..."
                : "Share tone, arc style, or power system thoughts..."
            }
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
          />
          <button
            className="btn-primary shrink-0 p-2.5"
            onClick={handleSend}
            disabled={busy || !input.trim()}
            aria-label="Send message"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}

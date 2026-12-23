import { useEffect, useState } from "react";
import {
  CheckCircle2,
  XCircle,
  ChevronDown,
  ChevronRight,
  RefreshCw,
  Save,
  KeyRound,
  Cpu,
  Shield,
} from "lucide-react";
import { api } from "../lib/api";
import { AppSettings, SpendSummary } from "../lib/types";

const ROLE_META: Record<string, { label: string; hint: string }> = {
  writer: { label: "Primary Writer", hint: "Drafts chapters and scenes from briefs" },
  patch: { label: "Patch & Auto-Repair", hint: "Applies fix pins and repairs continuity issues" },
  planner: { label: "Story Architect", hint: "Builds storyboards, characters, and world bibles" },
  critic: { label: "Critics & Rehearsal", hint: "Runs beta-reader reviews and roleplay scenes" },
  state_updater: { label: "State Extractor", hint: "Proposes canon updates after chapter approval" },
};

const PROVIDER_HINT: Record<string, string> = {
  ollama: "Free local models running on your machine",
  opencode_go: "OpenCode Go OpenAI-compatible gateway",
  openrouter: "Single key for hundreds of cloud models",
  openai: "GPT-4o and GPT-4o-mini API",
  anthropic: "Claude Sonnet and Haiku API",
  gemini: "Google Gemini 2.5 Flash and Pro",
  fireworks: "Fast open-weights inference",
  together: "Hosted Llama and open models",
  custom: "LM Studio, vLLM, or any OpenAI-compatible server",
};

export function SettingsView() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [spend, setSpend] = useState<SpendSummary | null>(null);
  const [keyEdits, setKeyEdits] = useState<Record<string, string>>({});
  const [expandedId, setExpandedId] = useState<string | null>("ollama");
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; msg: string }>>({});
  const [ollamaModels, setOllamaModels] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api.get<{ settings: AppSettings; spend: SpendSummary }>("/settings").then((res) => {
      setSettings(res.settings);
      setSpend(res.spend);
      // Expand first configured cloud provider or ollama
      const active = Object.values(res.settings.providers).find(
        (p) => p.kind !== "ollama" && p.has_api_key
      );
      if (active) setExpandedId(active.id);
    });
  }, []);

  const detectOllama = async () => {
    setTestingId("ollama");
    try {
      const res = await api.get<{ available: boolean; models: string[]; error?: string }>(
        "/providers/ollama/detect"
      );
      setOllamaModels(res.models || []);
      setTestResults((prev) => ({
        ...prev,
        ollama: {
          ok: res.available,
          msg: res.available
            ? `Running locally — ${res.models.length} model(s) found`
            : "Ollama is not reachable on localhost:11434. Start it with `ollama serve`.",
        },
      }));
      setExpandedId("ollama");
    } finally {
      setTestingId(null);
    }
  };

  const testProvider = async (pid: string) => {
    const p = settings?.providers[pid];
    if (!p) return;
    setTestingId(pid);
    try {
      const res = await api.post<{ ok: boolean; message?: string; reply?: string; error?: string }>(
        "/providers/test",
        {
          provider_id: pid,
          api_key: keyEdits[pid] || undefined,
          base_url: p.base_url,
          model: p.default_model,
        }
      );
      setTestResults((prev) => ({
        ...prev,
        [pid]: {
          ok: res.ok,
          msg: res.ok ? res.message || `Connected (${p.default_model})` : res.error || "Connection failed",
        },
      }));
    } finally {
      setTestingId(null);
    }
  };

  const saveAll = async () => {
    if (!settings) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      const providersPatch: Record<string, Record<string, unknown>> = {};
      for (const [pid, p] of Object.entries(settings.providers)) {
        providersPatch[pid] = { ...p, api_key: keyEdits[pid] || undefined };
      }
      const res = await api.put<{ settings: AppSettings; spend: SpendSummary }>("/settings", {
        providers: providersPatch,
        routing: settings.routing,
        economy_mode: settings.economy_mode,
        daily_spend_cap_usd: settings.daily_spend_cap_usd,
        per_chapter_spend_cap_usd: settings.per_chapter_spend_cap_usd,
      });
      setSettings(res.settings);
      setSpend(res.spend);
      setKeyEdits({});
      setDirty(false);
      setStatusMsg({ ok: true, text: "Saved to ~/.tolstoy/config.json. Keys stay outside your novel folders." });
    } catch (e) {
      setStatusMsg({ ok: false, text: e instanceof Error ? e.message : "Failed to save settings" });
    } finally {
      setSaving(false);
    }
  };

  if (!settings) {
    return <div className="py-12 text-center text-sm text-stone-500">Loading AI configuration...</div>;
  }

  const providerList = Object.values(settings.providers);
  const configuredCount = providerList.filter((p) => p.kind === "ollama" || p.has_api_key).length;

  return (
    <div className="mx-auto max-w-4xl space-y-8 pb-10">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-800 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-stone-100">AI &amp; Settings</h1>
          <p className="mt-1 text-sm text-stone-400">
            Choose which model handles each writing role and connect your providers.
          </p>
        </div>
        <button
          className="btn-primary px-4 py-2 text-xs font-semibold"
          onClick={saveAll}
          disabled={saving}
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? "Saving..." : dirty ? "Save Changes" : "Save Settings"}
        </button>
      </div>

      {statusMsg && (
        <div
          className={`flex items-center gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
            statusMsg.ok
              ? "border-emerald-800/30 bg-emerald-950 text-emerald-300"
              : "border-red-800/30 bg-red-950 text-red-300"
          }`}
        >
          {statusMsg.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <XCircle className="h-4 w-4 shrink-0" />}
          {statusMsg.text}
        </div>
      )}

      {/* Section 1: Role Routing (What most users actually change) */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-stone-100">Model Routing by Role</h2>
        </div>
        <div className="overflow-hidden rounded-xl border border-stone-800 bg-stone-900">
          <div className="grid grid-cols-12 gap-3 border-b border-stone-800 bg-stone-950/60 px-4 py-2 text-[11px] font-semibold text-stone-400">
            <div className="col-span-4">Role</div>
            <div className="col-span-4">Provider</div>
            <div className="col-span-4">Model</div>
          </div>
          {Object.entries(settings.routing).map(([role, r]) => {
            const meta = ROLE_META[role] || { label: role.replace("_", " "), hint: "" };
            return (
              <div
                key={role}
                className="grid grid-cols-1 gap-3 border-b border-stone-800/70 px-4 py-3 last:border-b-0 md:grid-cols-12 md:items-center"
              >
                <div className="md:col-span-4">
                  <div className="text-xs font-semibold text-stone-100">{meta.label}</div>
                  {meta.hint && <div className="text-[11px] text-stone-500">{meta.hint}</div>}
                </div>
                <div className="md:col-span-4">
                  <select
                    className="input text-xs"
                    value={r.provider_id}
                    onChange={(e) => {
                      const nextProv = settings.providers[e.target.value];
                      setDirty(true);
                      setSettings({
                        ...settings,
                        routing: {
                          ...settings.routing,
                          [role]: {
                            ...r,
                            provider_id: e.target.value,
                            model: nextProv?.default_model || r.model,
                          },
                        },
                      });
                    }}
                  >
                    {providerList.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="md:col-span-4">
                  <input
                    className="input font-mono text-xs"
                    placeholder="model-name"
                    value={r.model}
                    onChange={(e) => {
                      setDirty(true);
                      setSettings({
                        ...settings,
                        routing: { ...settings.routing, [role]: { ...r, model: e.target.value } },
                      });
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section 2: Providers (Clean expandable list, zero wall of boxes) */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-stone-100">
              Providers
              <span className="ml-2 text-xs font-normal text-stone-500">
                {configuredCount} ready
              </span>
            </h2>
          </div>
          <button
            className="btn-secondary text-[11px]"
            onClick={detectOllama}
            disabled={testingId === "ollama"}
          >
            <RefreshCw className={`h-3 w-3 ${testingId === "ollama" ? "animate-spin" : ""}`} />
            Detect Local Ollama
          </button>
        </div>

        <div className="divide-y divide-stone-800 overflow-hidden rounded-xl border border-stone-800 bg-stone-900">
          {providerList.map((p) => {
            const isOpen = expandedId === p.id;
            const tr = testResults[p.id];
            const isReady = p.kind === "ollama" || Boolean(p.has_api_key) || Boolean(keyEdits[p.id]);
            const isEditingKey = Boolean(keyEdits[p.id]);

            return (
              <div key={p.id}>
                <button
                  type="button"
                  onClick={() => setExpandedId(isOpen ? null : p.id)}
                  className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-stone-950/60"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    {isOpen ? (
                      <ChevronDown className="h-4 w-4 shrink-0 text-stone-500" />
                    ) : (
                      <ChevronRight className="h-4 w-4 shrink-0 text-stone-500" />
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-stone-100">{p.name}</span>
                        {isReady ? (
                          <span className="badge bg-emerald-950 text-emerald-300">
                            {p.kind === "ollama" ? "Local" : isEditingKey ? "Unsaved key" : "Key saved"}
                          </span>
                        ) : (
                          <span className="badge bg-stone-800 text-stone-500">Not configured</span>
                        )}
                      </div>
                      <div className="truncate text-[11px] text-stone-500">
                        {PROVIDER_HINT[p.id] || p.base_url}
                      </div>
                    </div>
                  </div>
                  <div className="hidden shrink-0 items-center gap-2 font-mono text-[11px] text-stone-400 sm:flex">
                    {p.default_model}
                  </div>
                </button>

                {isOpen && (
                  <div className="space-y-4 border-t border-stone-800/70 bg-stone-950/60 px-5 py-4">
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <label className="block space-y-1">
                        <span className="text-[11px] font-medium text-stone-400">Endpoint Base URL</span>
                        <input
                          className="input font-mono text-xs"
                          value={p.base_url}
                          onChange={(e) => {
                            setDirty(true);
                            setSettings({
                              ...settings,
                              providers: {
                                ...settings.providers,
                                [p.id]: { ...p, base_url: e.target.value },
                              },
                            });
                          }}
                        />
                      </label>

                      <label className="block space-y-1">
                        <span className="text-[11px] font-medium text-stone-400">Default Model</span>
                        <input
                          className="input font-mono text-xs"
                          value={p.default_model}
                          onChange={(e) => {
                            setDirty(true);
                            setSettings({
                              ...settings,
                              providers: {
                                ...settings.providers,
                                [p.id]: { ...p, default_model: e.target.value },
                              },
                            });
                          }}
                        />
                      </label>
                    </div>

                    {p.kind !== "ollama" && (
                      <label className="block space-y-1">
                        <span className="text-[11px] font-medium text-stone-400">
                          API Key {p.has_api_key ? `— currently saved as ${p.api_key_masked}` : ""}
                        </span>
                        <input
                          type="password"
                          className="input font-mono text-xs"
                          placeholder={p.has_api_key ? "Leave blank to keep existing key, or paste a new one" : "Paste API key..."}
                          value={keyEdits[p.id] || ""}
                          onChange={(e) => {
                            setDirty(true);
                            setKeyEdits({ ...keyEdits, [p.id]: e.target.value });
                          }}
                        />
                      </label>
                    )}

                    {p.id === "ollama" && ollamaModels.length > 0 && (
                      <div className="space-y-1.5">
                        <span className="text-[11px] font-medium text-stone-400">
                          Installed local models (click to use as default)
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {ollamaModels.map((m) => (
                            <button
                              key={m}
                              type="button"
                              onClick={() => {
                                setDirty(true);
                                setSettings({
                                  ...settings,
                                  providers: {
                                    ...settings.providers,
                                    ollama: { ...p, default_model: m },
                                  },
                                });
                              }}
                              className={`badge cursor-pointer font-mono transition-colors ${
                                p.default_model === m
                                  ? "bg-amber-600/20 text-amber-400"
                                  : "bg-stone-800 text-stone-300 hover:bg-stone-700"
                              }`}
                            >
                              {m}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => testProvider(p.id)}
                        disabled={testingId === p.id}
                      >
                        <RefreshCw className={`h-3 w-3 ${testingId === p.id ? "animate-spin" : ""}`} />
                        {testingId === p.id ? "Testing..." : "Test Connection"}
                      </button>

                      {tr && (
                        <div
                          className={`flex items-center gap-1.5 text-xs ${
                            tr.ok ? "text-emerald-400" : "text-red-300"
                          }`}
                        >
                          {tr.ok ? (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 shrink-0" />
                          )}
                          <span>{tr.msg}</span>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* Section 3: Spend Guardrails */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-stone-100">Spend Guardrails</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 rounded-xl border border-stone-800 bg-stone-900 p-4 sm:grid-cols-4 sm:items-end">
          <div>
            <div className="text-[11px] font-medium text-stone-400">Spent today</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-stone-100">
              ${(spend?.today_usd ?? 0).toFixed(4)}
            </div>
          </div>
          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-stone-400">Daily cap (USD)</span>
            <input
              type="number"
              step="0.5"
              min="0"
              className="input font-mono text-xs tabular-nums"
              value={settings.daily_spend_cap_usd}
              onChange={(e) => {
                setDirty(true);
                setSettings({ ...settings, daily_spend_cap_usd: Number(e.target.value) });
              }}
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-stone-400">Per-chapter cap (USD)</span>
            <input
              type="number"
              step="0.1"
              min="0"
              className="input font-mono text-xs tabular-nums"
              value={settings.per_chapter_spend_cap_usd}
              onChange={(e) => {
                setDirty(true);
                setSettings({ ...settings, per_chapter_spend_cap_usd: Number(e.target.value) });
              }}
            />
          </label>
          <label className="flex cursor-pointer items-center gap-2 pb-1.5 text-xs text-stone-300">
            <input
              type="checkbox"
              checked={settings.economy_mode}
              onChange={(e) => {
                setDirty(true);
                setSettings({ ...settings, economy_mode: e.target.checked });
              }}
            />
            <span>Economy mode</span>
          </label>
        </div>
      </section>
    </div>
  );
}

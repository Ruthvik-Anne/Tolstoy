import { useEffect, useState } from "react";
import {
  CheckCircle2,
  XCircle,
  RefreshCw,
  Save,
  ChevronDown,
  ChevronRight,
  CopyCheck,
} from "lucide-react";
import { api } from "../lib/api";
import { PrivacyPanel } from "./privacy/PrivacyPanel";
import { AppSettings, SpendSummary } from "../lib/types";

const ROLE_LABELS: Record<string, string> = {
  writer: "Primary Writer",
  patch: "Patch & Auto-Repair",
  planner: "Story Architect",
  critic: "Critics & Rehearsal",
  state_updater: "State Extractor",
};

const PROVIDER_HINT: Record<string, string> = {
  ollama: "Local free models (localhost:11434)",
  opencode_go: "$10/month subscription. OpenCode says it is meant for coding agents and monitors for abuse, so using it for fiction may get your account limited. DeepSeek needs the Global region enabled in OpenCode settings.",
  openrouter: "Cheapest simple option: one pay-as-you-go key, DeepSeek by default, well under a cent per chapter draft.",
  nanogpt: "$12/month subscription covering DeepSeek, GLM and other open models, apps included. Use outside the allowance can be billed to your balance.",
  openai: "OpenAI API key. ChatGPT Pro and Business can claim API credit; Plus cannot.",
  anthropic: "Anthropic API key, billed per use, separate from a claude.ai chat plan.",
  gemini: "Has a free tier, but Google may use free-tier text, your manuscript included, to improve its products. Paid tier does not.",
  fireworks: "Fireworks AI inference",
  together: "Together AI inference",
  custom: "LM Studio, vLLM, or any OpenAI-compatible URL",
};

export function SettingsView() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [spend, setSpend] = useState<SpendSummary | null>(null);
  const [selectedPid, setSelectedPid] = useState<string>("openrouter");
  const [keyEdits, setKeyEdits] = useState<Record<string, string>>({});
  const [fetchedModels, setFetchedModels] = useState<Record<string, string[]>>({});
  const [testing, setTesting] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; msg: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    api.get<{ settings: AppSettings; spend: SpendSummary }>("/settings").then((res) => {
      setSettings(res.settings);
      setSpend(res.spend);
      const writerPid = res.settings.routing.writer?.provider_id;
      // New setups start on the Ollama default; show a cloud provider instead, where a key can be pasted.
      if (writerPid && writerPid !== "ollama" && res.settings.providers[writerPid]) {
        setSelectedPid(writerPid);
      }
    });
  }, []);

  if (!settings) {
    return <div className="py-12 text-center text-sm text-stone-500">Loading settings...</div>;
  }

  const providerList = Object.values(settings.providers);
  const activeProv = settings.providers[selectedPid] || providerList[0];
  const models = fetchedModels[activeProv.id] || [];

  const applyToAllRoles = () => {
    const nextRouting = { ...settings.routing };
    for (const role of Object.keys(nextRouting)) {
      nextRouting[role] = {
        ...nextRouting[role],
        provider_id: activeProv.id,
        model: activeProv.default_model,
      };
    }
    setSettings({ ...settings, routing: nextRouting });
    setStatusMsg({
      ok: true,
      text: `Assigned ${activeProv.name} (${activeProv.default_model}) to all ${Object.keys(nextRouting).length} roles. Click Save to persist.`,
    });
  };

  const fetchModels = async () => {
    setFetching(true);
    setTestResult(null);
    try {
      const res = await api.post<{ ok: boolean; models: string[]; error?: string }>(
        "/providers/models",
        {
          provider_id: activeProv.id,
          api_key: keyEdits[activeProv.id] || undefined,
          base_url: activeProv.base_url,
        }
      );
      if (res.ok && res.models.length > 0) {
        setFetchedModels((prev) => ({ ...prev, [activeProv.id]: res.models }));
        setTestResult({ ok: true, msg: `Found ${res.models.length} model(s).` });
      } else {
        setTestResult({ ok: false, msg: res.error || "No models returned by this endpoint." });
      }
    } catch (e) {
      setTestResult({ ok: false, msg: e instanceof Error ? e.message : "Failed to fetch models." });
    } finally {
      setFetching(false);
    }
  };

  const testConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.post<{ ok: boolean; message?: string; error?: string }>(
        "/providers/test",
        {
          provider_id: activeProv.id,
          api_key: keyEdits[activeProv.id] || undefined,
          base_url: activeProv.base_url,
          model: activeProv.default_model,
        }
      );
      setTestResult({
        ok: res.ok,
        msg: res.ok ? res.message || `Connected (${activeProv.default_model}).` : res.error || "Connection failed.",
      });
    } catch (e) {
      setTestResult({ ok: false, msg: e instanceof Error ? e.message : "Connection test failed." });
    } finally {
      setTesting(false);
    }
  };

  const saveAll = async () => {
    setSaving(true);
    setStatusMsg(null);
    try {
      const providersPatch: Record<string, Record<string, unknown>> = {};
      for (const [pid, p] of Object.entries(settings.providers)) {
        providersPatch[pid] = { ...p, api_key: keyEdits[pid] || undefined };
      }
      const res = await api.put<{
        settings: AppSettings;
        spend: SpendSummary;
        auto_routed: string | null;
      }>("/settings", {
        providers: providersPatch,
        routing: settings.routing,
        economy_mode: settings.economy_mode,
        daily_spend_cap_usd: settings.daily_spend_cap_usd,
        per_chapter_spend_cap_usd: settings.per_chapter_spend_cap_usd,
      });
      setSettings(res.settings);
      setSpend(res.spend);
      setKeyEdits({});
      const routed = res.auto_routed ? res.settings.providers[res.auto_routed] : null;
      setStatusMsg({
        ok: true,
        text: routed
          ? `Saved. All writing roles now use ${routed.name}, and each request is billed by ${routed.name}. Change this under Advanced.`
          : "Saved to ~/.tolstoy/config.json (never stored inside novel folders).",
      });
    } catch (e) {
      setStatusMsg({ ok: false, text: e instanceof Error ? e.message : "Failed to save settings." });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6 pb-10">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-stone-100">AI Connection</h1>
          <p className="mt-0.5 text-xs text-stone-400">
            Connect one provider and start writing. Keys stay local in ~/.tolstoy/config.json.
          </p>
        </div>
        <button className="btn-primary px-4 py-2 text-xs font-semibold" onClick={saveAll} disabled={saving}>
          <Save className="h-3.5 w-3.5" />
          {saving ? "Saving..." : "Save"}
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
          <span>{statusMsg.text}</span>
        </div>
      )}

      {/* Calm Single-Card Provider Setup (OpenResearch-style) */}
      <section className="card space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-xs font-medium text-stone-300">Provider</span>
            <select
              className="input text-sm"
              value={activeProv.id}
              onChange={(e) => {
                setSelectedPid(e.target.value);
                setTestResult(null);
              }}
            >
              {providerList.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.kind === "ollama" ? " (Local)" : p.has_api_key ? " (Saved)" : ""}
                </option>
              ))}
            </select>
            <span className="block text-[11px] text-stone-500">
              {PROVIDER_HINT[activeProv.id] || activeProv.base_url}
            </span>
          </label>

          <label className="block space-y-1">
            <span className="text-xs font-medium text-stone-300">Model</span>
            <div className="flex gap-1.5">
              <input
                className="input flex-1 font-mono text-xs"
                list={`models-${activeProv.id}`}
                placeholder="e.g. deepseek/deepseek-v4.1-flash"
                value={activeProv.default_model}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    providers: {
                      ...settings.providers,
                      [activeProv.id]: { ...activeProv, default_model: e.target.value },
                    },
                  })
                }
              />
              <button
                type="button"
                className="btn-secondary shrink-0 text-[11px]"
                onClick={fetchModels}
                disabled={fetching}
                title="Fetch available models from endpoint"
              >
                <RefreshCw className={`h-3 w-3 ${fetching ? "animate-spin" : ""}`} />
                {fetching ? "..." : "Fetch"}
              </button>
            </div>
            {models.length > 0 && (
              <datalist id={`models-${activeProv.id}`}>
                {models.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
            )}
          </label>
        </div>

        <label className="block space-y-1">
          <span className="text-xs font-medium text-stone-300">Endpoint Base URL</span>
          <input
            className="input font-mono text-xs"
            value={activeProv.base_url}
            onChange={(e) =>
              setSettings({
                ...settings,
                providers: {
                  ...settings.providers,
                  [activeProv.id]: { ...activeProv, base_url: e.target.value },
                },
              })
            }
          />
        </label>

        {activeProv.kind !== "ollama" && (
          <label className="block space-y-1">
            <span className="text-xs font-medium text-stone-300">
              API Key {activeProv.has_api_key ? `— saved (${activeProv.api_key_masked})` : ""}
            </span>
            <input
              type="password"
              className="input font-mono text-xs"
              placeholder={activeProv.has_api_key ? "Leave blank to keep saved key" : "Paste your API key..."}
              value={keyEdits[activeProv.id] || ""}
              onChange={(e) => setKeyEdits({ ...keyEdits, [activeProv.id]: e.target.value })}
            />
          </label>
        )}

        {models.length > 0 && (
          <div className="space-y-1.5">
            <span className="text-[11px] font-medium text-stone-400">Available models (click to select)</span>
            <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
              {models.slice(0, 30).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() =>
                    setSettings({
                      ...settings,
                      providers: {
                        ...settings.providers,
                        [activeProv.id]: { ...activeProv, default_model: m },
                      },
                    })
                  }
                  className={`badge cursor-pointer font-mono transition-colors ${
                    activeProv.default_model === m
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

        <div className="flex flex-wrap items-center gap-2 border-t border-stone-800 pt-3">
          <button type="button" className="btn-secondary" onClick={testConnection} disabled={testing}>
            <RefreshCw className={`h-3 w-3 ${testing ? "animate-spin" : ""}`} />
            {testing ? "Testing..." : "Test Connection"}
          </button>
          <button type="button" className="btn-primary" onClick={applyToAllRoles}>
            <CopyCheck className="h-3.5 w-3.5" />
            Use same model for all
          </button>
        </div>

        {testResult && (
          <div
            className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
              testResult.ok
                ? "border-emerald-800/30 bg-emerald-950 text-emerald-300"
                : "border-red-800/30 bg-red-950 text-red-300"
            }`}
          >
            {testResult.ok ? (
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            ) : (
              <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            )}
            <span className="break-words">{testResult.msg}</span>
          </div>
        )}
      </section>

      {/* Collapsible Advanced: Per-role routing & spend guardrails */}
      <section className="rounded-xl border border-stone-800 bg-stone-900">
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-semibold text-stone-200"
        >
          <span>Advanced: Per-role routing &amp; spend caps</span>
          {showAdvanced ? <ChevronDown className="h-4 w-4 text-stone-500" /> : <ChevronRight className="h-4 w-4 text-stone-500" />}
        </button>

        {showAdvanced && (
          <div className="space-y-5 border-t border-stone-800 p-4 text-xs">
            <div className="space-y-2">
              {Object.entries(settings.routing).map(([role, r]) => (
                <div key={role} className="grid grid-cols-1 gap-2 sm:grid-cols-3 sm:items-center">
                  <div className="font-medium text-stone-200">{ROLE_LABELS[role] || role}</div>
                  <select
                    className="input text-xs"
                    value={r.provider_id}
                    onChange={(e) => {
                      const nextP = settings.providers[e.target.value];
                      setSettings({
                        ...settings,
                        routing: {
                          ...settings.routing,
                          [role]: { ...r, provider_id: e.target.value, model: nextP?.default_model || r.model },
                        },
                      });
                    }}
                  >
                    {providerList.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                  <input
                    className="input font-mono text-xs"
                    value={r.model}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        routing: { ...settings.routing, [role]: { ...r, model: e.target.value } },
                      })
                    }
                  />
                </div>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-3 border-t border-stone-800 pt-4 sm:grid-cols-4 sm:items-end">
              <div>
                <div className="text-[11px] text-stone-400">Spent today</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-stone-100">
                  ${(spend?.today_usd ?? 0).toFixed(4)}
                </div>
              </div>
              <label className="block space-y-1">
                <span className="text-[11px] text-stone-400">Daily cap ($)</span>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  className="input font-mono text-xs tabular-nums"
                  value={settings.daily_spend_cap_usd}
                  onChange={(e) => setSettings({ ...settings, daily_spend_cap_usd: Number(e.target.value) })}
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] text-stone-400">Chapter cap ($)</span>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  className="input font-mono text-xs tabular-nums"
                  value={settings.per_chapter_spend_cap_usd}
                  onChange={(e) => setSettings({ ...settings, per_chapter_spend_cap_usd: Number(e.target.value) })}
                />
              </label>
              <label className="flex cursor-pointer items-center gap-2 pb-1.5 text-stone-300">
                <input
                  type="checkbox"
                  checked={settings.economy_mode}
                  onChange={(e) => setSettings({ ...settings, economy_mode: e.target.checked })}
                />
                <span>Economy mode</span>
              </label>
            </div>
          </div>
        )}
      </section>
      <PrivacyPanel />
    </div>
  );
}

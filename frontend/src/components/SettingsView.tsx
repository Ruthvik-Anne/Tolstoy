import { useEffect, useState } from "react";
import { Save, CheckCircle2, XCircle, Search } from "lucide-react";
import { api } from "../lib/api";
import { AppSettings, SpendSummary } from "../lib/types";

export function SettingsView() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [spend, setSpend] = useState<SpendSummary | null>(null);
  const [keyEdits, setKeyEdits] = useState<Record<string, string>>({});
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; msg: string }>>({});
  const [ollamaModels, setOllamaModels] = useState<string[]>([]);
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    api.get<{ settings: AppSettings; spend: SpendSummary }>("/settings").then((res) => {
      setSettings(res.settings);
      setSpend(res.spend);
    });
  }, []);

  const detectOllama = async () => {
    const res = await api.get<{ available: boolean; models: string[]; error?: string }>(
      "/providers/ollama/detect"
    );
    setOllamaModels(res.models || []);
    setTestResults((prev) => ({
      ...prev,
      ollama: {
        ok: res.available,
        msg: res.available ? `Online (${res.models.length} models)` : res.error || "Unreachable",
      },
    }));
  };

  const testProvider = async (pid: string) => {
    const p = settings?.providers[pid];
    if (!p) return;
    const res = await api.post<{ ok: boolean; message?: string; reply?: string; error?: string }>(
      "/providers/test",
      { provider_id: pid, api_key: keyEdits[pid] || undefined, base_url: p.base_url, model: p.default_model }
    );
    setTestResults((prev) => ({
      ...prev,
      [pid]: { ok: res.ok, msg: res.ok ? res.message || res.reply || "Connected" : res.error || "Failed" },
    }));
  };

  const saveAll = async () => {
    if (!settings) return;
    const providersPatch: Record<string, Record<string, unknown>> = {};
    for (const [pid, p] of Object.entries(settings.providers)) {
      providersPatch[pid] = {
        ...p,
        api_key: keyEdits[pid] || undefined,
      };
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
    setStatusMsg("Settings saved locally (~/.tolstoy/config.json). Keys are never placed inside novel folders.");
  };

  if (!settings) return <div className="text-sm text-stone-400">Loading settings...</div>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-stone-100">AI Providers & Cost Guardrails</h2>
          <p className="text-xs text-stone-400">
            Provider-agnostic routing with local key storage, Ollama auto-detect, and spend caps.
          </p>
          {statusMsg && <div className="mt-1 text-xs text-emerald-400">{statusMsg}</div>}
        </div>
        <div className="flex gap-2">
          <button className="btn-secondary" onClick={detectOllama}>
            <Search className="h-3.5 w-3.5" /> Detect Ollama
          </button>
          <button className="btn-primary" onClick={saveAll}>
            <Save className="h-3.5 w-3.5" /> Save Settings
          </button>
        </div>
      </div>

      {/* Spend Summary */}
      {spend && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <div className="card">
            <div className="text-[11px] text-stone-400">Spend Today</div>
            <div className="mt-1 text-xl font-semibold text-stone-100">${spend.today_usd.toFixed(4)}</div>
          </div>
          <div className="card">
            <div className="text-[11px] text-stone-400">Daily Cap</div>
            <input
              type="number"
              step="0.5"
              className="input mt-1"
              value={settings.daily_spend_cap_usd}
              onChange={(e) =>
                setSettings({ ...settings, daily_spend_cap_usd: Number(e.target.value) })
              }
            />
          </div>
          <div className="card">
            <div className="text-[11px] text-stone-400">Per-Chapter Cap</div>
            <input
              type="number"
              step="0.1"
              className="input mt-1"
              value={settings.per_chapter_spend_cap_usd}
              onChange={(e) =>
                setSettings({ ...settings, per_chapter_spend_cap_usd: Number(e.target.value) })
              }
            />
          </div>
          <div className="card flex flex-col justify-between">
            <div className="text-[11px] text-stone-400">Economy Mode</div>
            <label className="mt-1 flex cursor-pointer items-center gap-2 text-xs text-stone-200">
              <input
                type="checkbox"
                checked={settings.economy_mode}
                onChange={(e) => setSettings({ ...settings, economy_mode: e.target.checked })}
              />
              Clamp token output
            </label>
          </div>
        </div>
      )}

      {/* Providers */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {Object.values(settings.providers).map((p) => {
          const tr = testResults[p.id];
          return (
            <div key={p.id} className="card space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-stone-100">{p.name}</div>
                <button className="btn-secondary text-[11px]" onClick={() => testProvider(p.id)}>
                  Test Connection
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  className="input text-xs"
                  placeholder="Base URL"
                  value={p.base_url}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      providers: { ...settings.providers, [p.id]: { ...p, base_url: e.target.value } },
                    })
                  }
                />
                <input
                  className="input text-xs"
                  placeholder="Default model"
                  value={p.default_model}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      providers: {
                        ...settings.providers,
                        [p.id]: { ...p, default_model: e.target.value },
                      },
                    })
                  }
                />
              </div>
              {p.kind !== "ollama" && (
                <input
                  type="password"
                  className="input text-xs"
                  placeholder={p.has_api_key ? `Saved (${p.api_key_masked})` : "Paste API key..."}
                  value={keyEdits[p.id] || ""}
                  onChange={(e) => setKeyEdits({ ...keyEdits, [p.id]: e.target.value })}
                />
              )}
              {p.id === "ollama" && ollamaModels.length > 0 && (
                <div className="text-[11px] text-emerald-400">
                  Detected: {ollamaModels.join(", ")}
                </div>
              )}
              {tr && (
                <div className={`flex items-center gap-1.5 text-[11px] ${tr.ok ? "text-emerald-400" : "text-red-400"}`}>
                  {tr.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                  {tr.msg}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Per-Role Routing */}
      <div className="card space-y-3">
        <div className="text-sm font-semibold text-stone-100">Per-Role Model Routing</div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
          {Object.entries(settings.routing).map(([role, r]) => (
            <div key={role} className="rounded border border-stone-800 bg-stone-950 p-3 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                {role.replace("_", " ")}
              </div>
              <select
                className="input text-xs"
                value={r.provider_id}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    routing: {
                      ...settings.routing,
                      [role]: { ...r, provider_id: e.target.value },
                    },
                  })
                }
              >
                {Object.values(settings.providers).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <input
                className="input text-xs"
                placeholder="Model"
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
      </div>
    </div>
  );
}

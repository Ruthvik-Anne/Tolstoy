import { useEffect, useState } from "react";
import { Puzzle, Plus, Trash2, Play } from "lucide-react";
import { api } from "../lib/api";

interface PluginLintRule {
  id: string;
  name: string;
  pattern: string;
  severity: "error" | "warning" | "info";
  message: string;
}

interface PluginRecord {
  manifest: {
    id: string;
    name: string;
    version: string;
    author: string;
    description: string;
    capabilities: string[];
    enabled: boolean;
    banned_phrases: string[];
    lint_rules: PluginLintRule[];
    spark_actions: { id: string; label: string; directive: string }[];
  };
  source: "builtin" | "user";
  path: string;
}

const STARTER_MANIFEST = JSON.stringify(
  {
    id: "custom-voice-guard",
    name: "Custom Voice Guard",
    version: "1.0.0",
    author: "Director",
    description: "Flags custom forbidden phrases and adds a Spark action.",
    capabilities: ["linter", "spark_action"],
    enabled: true,
    banned_phrases: ["very unique"],
    lint_rules: [
      {
        id: "double_exclaim",
        name: "Multiple Exclamation Marks",
        pattern: "!{2,}",
        severity: "warning",
        message: "Use a single exclamation mark or let word choice carry the punch.",
      },
    ],
    spark_actions: [
      {
        id: "tighten_beat",
        label: "Tighten Beat",
        directive: "Trim redundant adjectives and sharpen the closing rhythm.",
      },
    ],
  },
  null,
  2
);

export function PluginsView() {
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [showInstall, setShowInstall] = useState(false);
  const [manifestText, setManifestText] = useState(STARTER_MANIFEST);
  const [sampleText, setSampleText] = useState("She suddenly noticed the door!! [LVL: 4]");
  const [lintHits, setLintHits] = useState<
    { plugin_name: string; rule_name: string; severity: string; message: string }[]
  >([]);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const list = await api.get<PluginRecord[]>("/plugins");
    setPlugins(list);
  };

  useEffect(() => {
    load();
  }, []);

  const toggle = async (pid: string, enabled: boolean) => {
    await api.put(`/plugins/${pid}/toggle`, { enabled });
    setMsg(`Plugin '${pid}' ${enabled ? "enabled" : "disabled"}.`);
    await load();
  };

  const install = async () => {
    try {
      const parsed = JSON.parse(manifestText);
      await api.post("/plugins", parsed);
      setShowInstall(false);
      setMsg(`Installed plugin '${parsed.name || parsed.id}'.`);
      await load();
    } catch (e) {
      setMsg(`Install failed: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const remove = async (pid: string) => {
    await fetch(`/api/plugins/${pid}`, { method: "DELETE" });
    setMsg(`Uninstalled '${pid}'.`);
    await load();
  };

  const runTestLint = async () => {
    const hits = await api.post<typeof lintHits>("/plugins/lint", { text: sampleText });
    setLintHits(hits);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-stone-100">Plugin Ecosystem</h2>
          <p className="text-xs text-stone-400">
            Local-first, zero-overhead JSON manifest plugins for custom linters, banned phrases, and Director Spark actions.
          </p>
          {msg && <div className="mt-1 text-xs text-emerald-400">{msg}</div>}
        </div>
        <button className="btn-primary" onClick={() => setShowInstall(!showInstall)}>
          <Plus className="h-3.5 w-3.5" /> {showInstall ? "Close Installer" : "Install Plugin"}
        </button>
      </div>

      {showInstall && (
        <div className="card space-y-2 border-amber-800/60">
          <div className="text-xs font-semibold text-amber-300">Install / Create Plugin from Manifest JSON</div>
          <textarea
            className="h-64 w-full rounded bg-stone-950 p-3 font-mono text-xs text-stone-200 focus:outline-none"
            value={manifestText}
            onChange={(e) => setManifestText(e.target.value)}
          />
          <button className="btn-primary" onClick={install}>Install into ~/.tolstoy/plugins/</button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {plugins.map((rec) => {
          const m = rec.manifest;
          return (
            <div key={m.id} className="card space-y-2 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Puzzle className="h-4 w-4 text-amber-400" />
                  <div>
                    <div className="text-sm font-semibold text-stone-100">{m.name}</div>
                    <div className="text-[10px] text-stone-500">
                      {m.id} · v{m.version} · {m.author} · {rec.source}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <label className="flex cursor-pointer items-center gap-1 text-[11px] text-stone-300">
                    <input
                      type="checkbox"
                      checked={m.enabled}
                      onChange={(e) => toggle(m.id, e.target.checked)}
                    />
                    {m.enabled ? "On" : "Off"}
                  </label>
                  {rec.source === "user" && (
                    <button aria-label={`Uninstall plugin ${m.name}`} className="btn-ghost p-2 text-stone-500 hover:text-red-400" onClick={() => remove(m.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
              <p className="text-stone-300">{m.description}</p>
              <div className="flex flex-wrap gap-1.5">
                {m.capabilities.map((c) => (
                  <span key={c} className="badge bg-stone-800 text-amber-300">{c}</span>
                ))}
                <span className="badge bg-stone-800 text-stone-400">{m.lint_rules.length} rule(s)</span>
                <span className="badge bg-stone-800 text-stone-400">{m.spark_actions.length} spark(s)</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Linter Test Sandbox */}
      <div className="card space-y-2 text-xs">
        <div className="font-semibold text-stone-200">Test Enabled Plugin Linters</div>
        <div className="flex gap-2">
          <input className="input flex-1" value={sampleText} onChange={(e) => setSampleText(e.target.value)} />
          <button className="btn-secondary shrink-0" onClick={runTestLint}>
            <Play className="h-3.5 w-3.5" /> Run Lint
          </button>
        </div>
        {lintHits.length > 0 && (
          <div className="space-y-1.5 pt-1">
            {lintHits.map((h, i) => (
              <div key={i} className="rounded bg-stone-950 px-3 py-2">
                <span className="badge bg-stone-800 text-amber-300 mr-2">{h.plugin_name}</span>
                <strong className="text-stone-100">{h.rule_name}:</strong>{" "}
                <span className="text-stone-300">{h.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { GitBranch, GitCommit, GitMerge, RotateCcw, Plus, Cloud } from "lucide-react";
import { api } from "../lib/api";

interface GitLogEntry {
  short_hash: string;
  hash: string;
  message: string;
  date: string;
  author: string;
}

export function GitView({ novelId }: { novelId: string }) {
  const [branch, setBranch] = useState("main");
  const [dirty, setDirty] = useState(false);
  const [remotes, setRemotes] = useState<string[]>([]);
  const [remoteName, setRemoteName] = useState("origin");
  const [remoteUrl, setRemoteUrl] = useState("");
  const [branches, setBranches] = useState<{ name: string; current: boolean }[]>([]);
  const [log, setLog] = useState<GitLogEntry[]>([]);
  const [newBranch, setNewBranch] = useState("");
  const [commitMsg, setCommitMsg] = useState("");
  const [diffText, setDiffText] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    const res = await api.get<{
      status: { branch: string; dirty: boolean; remotes?: string[] };
      branches: { name: string; current: boolean }[];
      log: GitLogEntry[];
    }>(`/novels/${novelId}/git/status`);
    setBranch(res.status.branch);
    setDirty(res.status.dirty);
    setRemotes(res.status.remotes || []);
    setBranches(res.branches);
    setLog(res.log);
  }, [novelId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCommit = async () => {
    if (!commitMsg.trim()) return;
    const res = await api.post<{ message: string }>(`/novels/${novelId}/git/commit`, {
      message: commitMsg.trim(),
    });
    setCommitMsg("");
    setMsg(res.message);
    await load();
  };

  const handleCreateBranch = async () => {
    if (!newBranch.trim()) return;
    const res = await api.post<{ ok: boolean; error?: string; branch?: string }>(
      `/novels/${novelId}/git/branches`,
      { name: newBranch.trim(), switch: true }
    );
    setMsg(res.ok ? `Created & switched to What-If branch '${res.branch}'.` : res.error || "Failed");
    setNewBranch("");
    await load();
  };

  const handleSwitch = async (name: string) => {
    const res = await api.post<{ ok: boolean; error?: string }>(`/novels/${novelId}/git/switch`, { name });
    setMsg(res.ok ? `Switched to '${name}'.` : res.error || "Failed");
    await load();
  };

  const handleMerge = async (name: string) => {
    const res = await api.post<{ ok: boolean; error?: string }>(`/novels/${novelId}/git/merge`, { name });
    setMsg(res.ok ? `Merged '${name}' into '${branch}'.` : res.error || "Merge conflict");
    await load();
  };

  const handleRollback = async (hash: string) => {
    const res = await api.post<{ ok: boolean }>(`/novels/${novelId}/git/rollback`, { commit_hash: hash });
    setMsg(res.ok ? `Rolled back to ${hash} (non-destructive commit).` : "Rollback failed");
    await load();
  };

  const handleAddRemote = async () => {
    if (!remoteUrl.trim()) return;
    const res = await api.post<{ ok: boolean; error?: string; remote?: string; url?: string }>(
      `/novels/${novelId}/git/remote`,
      { name: remoteName.trim() || "origin", url: remoteUrl.trim() }
    );
    setMsg(res.ok ? `Remote '${res.remote}' set to ${res.url}.` : res.error || "Failed to configure remote");
    if (res.ok) setRemoteUrl("");
    await load();
  };

  const showDiff = async (commit?: string) => {
    const res = await api.get<{ diff: string }>(
      `/novels/${novelId}/git/diff${commit ? `?commit=${commit}` : ""}`
    );
    setDiffText(res.diff || "(No diff)");
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold text-stone-100">Git History & What-If Branches</h2>
        <p className="text-xs text-stone-400">
          Every novel folder is an isolated Git repo with automatic semantic commits and safe What-If timelines.
        </p>
        {msg && <div className="mt-1 text-xs text-amber-300">{msg}</div>}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-stone-100">
              <GitBranch className="h-4 w-4 text-amber-400" /> Active: {branch}
            </div>
            <span className={`badge ${dirty ? "bg-amber-950 text-amber-300" : "bg-emerald-950 text-emerald-300"}`}>
              {dirty ? "Uncommitted edits" : "Clean"}
            </span>
          </div>
          <div className="flex gap-2">
            <input
              className="input"
              placeholder="New What-If branch (e.g. alt-ch5-betrayal)..."
              value={newBranch}
              onChange={(e) => setNewBranch(e.target.value)}
            />
            <button className="btn-primary shrink-0" onClick={handleCreateBranch}>
              <Plus className="h-3.5 w-3.5" /> Fork Branch
            </button>
          </div>
          <div className="space-y-1.5">
            {branches.map((b) => (
              <div key={b.name} className="flex items-center justify-between rounded bg-stone-950 px-3 py-2 text-xs">
                <span className={b.current ? "font-semibold text-amber-400" : "text-stone-300"}>
                  {b.current ? "● " : ""}{b.name}
                </span>
                {!b.current && (
                  <div className="flex gap-1.5">
                    <button className="btn-secondary text-[11px]" onClick={() => handleSwitch(b.name)}>
                      Switch
                    </button>
                    <button className="btn-secondary text-[11px]" onClick={() => handleMerge(b.name)}>
                      <GitMerge className="h-3 w-3" /> Promote
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="card space-y-3">
          <div className="text-sm font-semibold text-stone-100">Manual Checkpoint Commit</div>
          <div className="flex gap-2">
            <input
              className="input"
              placeholder="Commit message..."
              value={commitMsg}
              onChange={(e) => setCommitMsg(e.target.value)}
            />
            <button className="btn-secondary shrink-0" onClick={handleCommit}>
              <GitCommit className="h-3.5 w-3.5" /> Commit
            </button>
          </div>
          <button className="btn-ghost text-xs" onClick={() => showDiff()}>
            View Working Tree Diff
          </button>

          <div className="space-y-2 border-t border-stone-800 pt-3">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-stone-200">
              <Cloud className="h-3.5 w-3.5 text-amber-400" /> Backup Remote Repository
            </div>
            {remotes.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {remotes.map((r) => (
                  <span key={r} className="badge bg-stone-800 text-emerald-300">
                    {r}
                  </span>
                ))}
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <input
                className="input w-24 text-xs"
                placeholder="origin"
                value={remoteName}
                onChange={(e) => setRemoteName(e.target.value)}
                aria-label="Remote name"
              />
              <input
                className="input flex-1 text-xs"
                placeholder="https://github.com/user/my-novel.git"
                value={remoteUrl}
                onChange={(e) => setRemoteUrl(e.target.value)}
                aria-label="Remote repository URL"
              />
              <button className="btn-secondary shrink-0 text-xs" onClick={handleAddRemote}>
                Save Remote
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="card space-y-2">
        <div className="text-sm font-semibold text-stone-100">Commit History</div>
        <div className="space-y-1.5">
          {log.map((entry) => (
            <div key={entry.hash} className="flex flex-wrap items-center justify-between gap-2 rounded bg-stone-950 px-3 py-2 text-xs">
              <div>
                <span className="mr-2 font-mono text-amber-400">{entry.short_hash}</span>
                <span className="text-stone-200">{entry.message}</span>
                <span className="ml-2 text-[10px] text-stone-500">{entry.date.slice(0, 19)}</span>
              </div>
              <div className="flex gap-1.5">
                <button className="btn-secondary text-[11px]" onClick={() => showDiff(entry.hash)}>
                  Diff
                </button>
                <button className="btn-secondary text-[11px]" onClick={() => handleRollback(entry.hash)}>
                  <RotateCcw className="h-3 w-3" /> Rollback
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {diffText && (
        <pre className="max-h-96 overflow-auto rounded-lg border border-stone-800 bg-stone-950 p-4 font-mono text-[11px] text-stone-300">
          {diffText}
        </pre>
      )}
    </div>
  );
}

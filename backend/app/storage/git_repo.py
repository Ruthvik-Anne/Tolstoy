from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from app.storage.fs_store import atomic_write_text

SAFE_GITIGNORE = """# Tolstoy internal novel repo ignores
.tolstoy/
*.db
*.db-wal
*.db-shm
*.sqlite*
*.bak
*.tmp
.env
.env.*
.DS_Store
Thumbs.db
"""


class NovelGitRepo:
    """Internal per-novel Git repository wrapper (zero terminal required)."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()

    def _run(self, args: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(self.root),
            capture_output=True,
            text=True,
            check=check,
        )

    def is_initialized(self) -> bool:
        return (self.root / ".git").exists()

    def ensure_initialized(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        gitignore = self.root / ".gitignore"
        if not gitignore.exists():
            atomic_write_text(gitignore, SAFE_GITIGNORE)
        if not self.is_initialized():
            self._run(["init", "-b", "main"])
            self._run(["config", "user.name", "Tolstoy"])
            self._run(["config", "user.email", "director@tolstoy.local"])
            self.commit("chore: initialize Tolstoy novel repository")

    def status(self) -> dict[str, Any]:
        if not self.is_initialized():
            return {"initialized": False, "branch": "", "dirty": False, "changed_files": []}
        branch = self._run(["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
        proc = self._run(["status", "--porcelain"])
        changed = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        remotes = [r.strip() for r in self._run(["remote"]).stdout.splitlines() if r.strip()]
        return {
            "initialized": True,
            "branch": branch or "main",
            "dirty": bool(changed),
            "changed_files": changed,
            "remotes": remotes,
        }

    def commit(self, message: str) -> dict[str, Any]:
        if not self.is_initialized():
            self.ensure_initialized()
        self._run(["add", "-A"])
        diff_check = self._run(["diff", "--cached", "--quiet"])
        if diff_check.returncode == 0:
            head = self._run(["rev-parse", "--short", "HEAD"]).stdout.strip()
            return {"committed": False, "commit": head, "message": "Nothing to commit"}
        proc = self._run(["commit", "-m", message])
        if proc.returncode != 0:
            return {"committed": False, "commit": "", "message": proc.stderr.strip() or proc.stdout.strip()}
        head = self._run(["rev-parse", "--short", "HEAD"]).stdout.strip()
        return {"committed": True, "commit": head, "message": message}

    def log(self, limit: int = 30) -> list[dict[str, str]]:
        if not self.is_initialized():
            return []
        fmt = "%h%x1f%H%x1f%s%x1f%aI%x1f%an"
        proc = self._run(["log", f"-n{limit}", f"--pretty=format:{fmt}"])
        if proc.returncode != 0:
            return []
        entries: list[dict[str, str]] = []
        for line in proc.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 5:
                entries.append(
                    {
                        "short_hash": parts[0],
                        "hash": parts[1],
                        "message": parts[2],
                        "date": parts[3],
                        "author": parts[4],
                    }
                )
        return entries

    def diff(self, commit_hash: str | None = None, file_path: str | None = None) -> str:
        if not self.is_initialized():
            return ""
        args = ["diff"]
        if commit_hash:
            args = ["show", "--stat=120", "--patch", commit_hash]
        if file_path:
            args.extend(["--", file_path])
        proc = self._run(args)
        return proc.stdout

    def list_branches(self) -> list[dict[str, Any]]:
        if not self.is_initialized():
            return []
        proc = self._run(["branch", "--format=%(refname:short)%x1f%(HEAD)"])
        branches: list[dict[str, Any]] = []
        for line in proc.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 2:
                branches.append({"name": parts[0], "current": parts[1].strip() == "*"})
        return branches

    def create_branch(self, name: str, switch: bool = True) -> dict[str, Any]:
        safe = "".join(c if c.isalnum() or c in ("-", "_", "/") else "-" for c in name).strip("-")
        if not safe:
            return {"ok": False, "error": "Invalid branch name"}
        if self.status().get("dirty"):
            self.commit(f"chore: auto-save before branching {safe}")
        args = ["checkout", "-b", safe] if switch else ["branch", safe]
        proc = self._run(args)
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip()}
        return {"ok": True, "branch": safe}

    def switch_branch(self, name: str) -> dict[str, Any]:
        if self.status().get("dirty"):
            self.commit(f"chore: auto-save before switching to {name}")
        proc = self._run(["checkout", name])
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip()}
        return {"ok": True, "branch": name}

    def merge_branch(self, source_branch: str) -> dict[str, Any]:
        if self.status().get("dirty"):
            self.commit(f"chore: auto-save before merging {source_branch}")
        proc = self._run(["merge", "--no-ff", source_branch, "-m", f"merge: promote what-if branch {source_branch}"])
        if proc.returncode != 0:
            self._run(["merge", "--abort"])
            return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}
        return {"ok": True, "merged": source_branch}

    def rollback_to(self, commit_hash: str) -> dict[str, Any]:
        if not self.is_initialized():
            return {"ok": False, "error": "Git repo not initialized"}
        if self.status().get("dirty"):
            self.commit(f"chore: safety save before rollback to {commit_hash}")
        # Checkout files from target commit and create a new revert-style commit (non-destructive history!)
        proc = self._run(["checkout", commit_hash, "--", "."])
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip()}
        res = self.commit(f"rollback: restore state from {commit_hash}")
        return {"ok": True, **res}

    def add_remote(self, url: str, name: str = "origin") -> dict[str, Any]:
        remotes = [r.strip() for r in self._run(["remote"]).stdout.splitlines() if r.strip()]
        if name in remotes:
            proc = self._run(["remote", "set-url", name, url])
        else:
            proc = self._run(["remote", "add", name, url])
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip()}
        return {"ok": True, "remote": name, "url": url}

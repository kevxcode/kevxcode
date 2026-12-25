#!/usr/bin/env python3
"""Refresh the live @kevxcode profile graphics and push them to GitHub.

Runs daily via OpenCode automation (no GitHub Actions). Uses the GitHub CLI
credential store (auto-refreshing token) and the GitHub Git Data API, so no
local git installation is required.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "kevxcode/kevxcode"
BRANCH = "main"
LOGIN = "kevxcode"
AUTHOR = {
    "name": LOGIN,
    "email": "371146452+kevxcode@users.noreply.github.com",
}
TRACKED_FILES = [
    "assets/xmas-contributions.svg",
    "assets/xmas-languages.svg",
    "assets/xmas-hero.svg",
    "assets/xmas-footer.svg",
]


def log(message: str) -> None:
    print(message, flush=True)


def resolve_token() -> str:
    """Prefer the gh CLI token (it refreshes automatically), fall back to env."""
    candidates = []
    known = Path(r"C:\Program Files\GitHub CLI\gh.exe")
    if known.exists():
        candidates.append(str(known))
    found = shutil.which("gh")
    if found and found not in candidates:
        candidates.append(found)
    for gh in candidates:
        try:
            proc = subprocess.run(
                [gh, "auth", "token", "--hostname", "github.com"],
                capture_output=True,
                text=True,
                timeout=30,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as exc:
            log(f"gh auth token failed via {gh}: {exc}")
            continue
        if proc.returncode == 0:
            token = (proc.stdout or "").strip().splitlines()[0].strip() if (proc.stdout or "").strip() else ""
            if token:
                return token
        log("gh auth token unavailable via %s: %s" % (gh, (proc.stderr or "").strip()[:200]))
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    raise SystemExit("ERROR: no GitHub token (gh auth login or GITHUB_TOKEN required)")


def api(token: str, method: str, path: str, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "kevxcode-daily-refresh",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {method} {path} -> {exc.code}: {detail}") from exc


def run_generator(token: str) -> None:
    script = ROOT / "scripts" / "generate_contributions.py"
    env = os.environ.copy()
    env["GITHUB_TOKEN"] = token
    env["PYTHONIOENCODING"] = "utf-8"
    log("Refreshing SVGs from live GitHub data...")
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT),
        env=env,
        text=True,
        capture_output=True,
    )
    if proc.stdout:
        log(proc.stdout.rstrip())
    if proc.stderr:
        print(proc.stderr.rstrip(), file=sys.stderr, flush=True)
    if proc.returncode != 0:
        raise SystemExit(f"generator failed with exit code {proc.returncode}")


def push_paths(token: str, paths: list[str], message: str, deletions: list[str] | None = None) -> dict | None:
    deletions = deletions or []
    for attempt in range(1, 4):
        try:
            ref = api(token, "GET", f"/repos/{REPO}/git/ref/heads/{BRANCH}")
            base_sha = ref["object"]["sha"]
            base_commit = api(token, "GET", f"/repos/{REPO}/git/commits/{base_sha}")
            base_tree = base_commit["tree"]["sha"]

            entries = []
            for rel in paths:
                raw = (ROOT / rel.replace("/", os.sep)).read_bytes()
                blob = api(
                    token,
                    "POST",
                    f"/repos/{REPO}/git/blobs",
                    {"content": base64.b64encode(raw).decode("ascii"), "encoding": "base64"},
                )
                entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
                log(f"blob {rel} {blob['sha'][:10]} ({len(raw)} bytes)")
            for rel in deletions:
                entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": None})
                log(f"delete {rel}")

            new_tree = api(token, "POST", f"/repos/{REPO}/git/trees", {"base_tree": base_tree, "tree": entries})
            if new_tree["sha"] == base_tree:
                log("Remote files already up to date - no commit needed.")
                return None

            commit = api(
                token,
                "POST",
                f"/repos/{REPO}/git/commits",
                {
                    "message": message,
                    "tree": new_tree["sha"],
                    "parents": [base_sha],
                    "author": AUTHOR,
                    "committer": AUTHOR,
                },
            )
            api(token, "PATCH", f"/repos/{REPO}/git/refs/heads/{BRANCH}", {"sha": commit["sha"], "force": False})
            log(f"pushed {commit['sha']} {commit.get('html_url', '')}")
            return commit
        except RuntimeError as exc:
            text = str(exc)
            retryable = " -> 422:" in text or " -> 409:" in text
            if retryable and attempt < 3:
                log(f"push conflict (attempt {attempt}), retrying...")
                time.sleep(3)
                continue
            raise
    return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    token = resolve_token()
    run_generator(token)
    stamp = dt.date.today().isoformat()
    push_paths(
        token,
        TRACKED_FILES,
        f"chore: refresh live @kevxcode profile graphics ({stamp})",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

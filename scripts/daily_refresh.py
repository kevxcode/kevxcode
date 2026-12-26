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
import xml.etree.ElementTree as ET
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
    "assets/report-contributions.svg",
    "assets/report-languages.svg",
    "assets/report-hero.svg",
    "assets/report-footer.svg",
    "README.md",
]


def log(message: str) -> None:
    print(message, flush=True)


def gh_candidates() -> list[str]:
    """Locate gh.exe dynamically (env override, PATH, common install dirs)."""
    candidates: list[str] = []
    for env_name in ("GH_EXE", "GH_PATH"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(value)
    found = shutil.which("gh")
    if found:
        candidates.append(found)
    for base in (
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LOCALAPPDATA"),
    ):
        if not base:
            continue
        for suffix in (
            r"GitHub CLI\gh.exe",
            r"Programs\GitHub CLI\gh.exe",
            r"GitHubCLI\bin\gh.exe",
        ):
            path = Path(base) / suffix
            if path.exists():
                candidates.append(str(path))
    seen: set[str] = set()
    unique: list[str] = []
    for path in candidates:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def resolve_token() -> str:
    """Prefer the gh CLI token (it refreshes automatically), fall back to env."""
    failures: list[str] = []
    for gh in gh_candidates():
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
            failures.append(f"{gh}: {exc}")
            continue
        if proc.returncode == 0:
            lines = (proc.stdout or "").strip().splitlines()
            if lines and lines[0].strip():
                return lines[0].strip()
        detail = (proc.stderr or "").strip().replace("\r", " ").replace("\n", " ")[:200]
        failures.append(f"{gh}: exit {proc.returncode} {detail}".strip())
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if token:
        return token
    details = "; ".join(failures) if failures else "gh CLI not found"
    raise RuntimeError(
        "no GitHub token available - run `gh auth login` or set GITHUB_TOKEN "
        f"(tried: {details})"
    )


def load_svg(rel: str) -> bytes:
    """Read and XML-validate an SVG asset before it is pushed."""
    path = ROOT / rel.replace("/", os.sep)
    if not path.exists():
        raise RuntimeError(f"missing asset: {rel}")
    raw = path.read_bytes()
    if not raw.strip():
        raise RuntimeError(f"empty asset: {rel}")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise RuntimeError(f"invalid XML in {rel}: {exc}") from exc
    if not root.tag.lower().endswith("svg"):
        raise RuntimeError(f"{rel} is not an SVG document (root tag: {root.tag})")
    return raw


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
        raise RuntimeError(f"GitHub API {method} {path} -> HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub API {method} {path} -> network error: {exc.reason}") from exc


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
        raise RuntimeError(f"generator failed with exit code {proc.returncode}")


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
                if rel.lower().endswith(".svg"):
                    raw = load_svg(rel)
                else:
                    asset = ROOT / rel.replace("/", os.sep)
                    if not asset.exists():
                        raise RuntimeError(f"missing file: {rel}")
                    raw = asset.read_bytes()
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
    try:
        token = resolve_token()
        run_generator(token)
        svg_files = [rel for rel in TRACKED_FILES if rel.lower().endswith(".svg")]
        for rel in svg_files:
            load_svg(rel)
        log(f"XML validation passed for {len(svg_files)} SVGs.")
        stamp = dt.date.today().isoformat()
        push_paths(
            token,
            TRACKED_FILES,
            f"chore: refresh live @kevxcode profile graphics ({stamp})",
        )
    except Exception as exc:
        print(f"ERROR: daily refresh failed: {exc}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

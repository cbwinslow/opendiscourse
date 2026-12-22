"""Clone the wrapped upstream tools and launch their MCP servers, on any OS.

Replaces ``scripts/bootstrap_upstream.sh`` and ``scripts/mcp_run.sh`` (kept as thin
wrappers). Pinned clones are never floated to ``origin/HEAD``: re-audit, then change
the SHA here and in ``docs/mcp-servers.md`` together.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from .config import PROJECT_ROOT

UNITEDSTATES_CONGRESS = ("unitedstates-congress", "https://github.com/unitedstates/congress.git")

# name -> (url, pinned commit)
MCP_PINS: dict[str, tuple[str, str]] = {
    "congress": ("https://github.com/amurshak/congressMCP.git", "838687d2037421ad79b0cb31dd90cf3bf5136533"),
    "fec": ("https://github.com/sh-patterson/fec-mcp-server.git", "79f9ffd8a1619531a0b4777c37c963b623a7d482"),
    "census": (
        "https://github.com/uscensusbureau/us-census-bureau-data-api-mcp.git",
        "5dcaa637871b9ded5dab415118f9008c06d13f2a",
    ),
    "openstates": ("https://github.com/Travis-Prall/openstates-mcp.git", "77afca6d5999544d28380c4e930c41d51704b222"),
}


def vendor_root(root: Path | None = None) -> Path:
    """Return the gitignored folder that holds upstream clones."""
    return (root or PROJECT_ROOT) / "vendor"


def _git(*args: str, cwd: Path | None = None) -> str:
    """Run git, returning stdout; raise with git's own message on failure."""
    if shutil.which("git") is None:
        raise RuntimeError("git is not installed or not on PATH")
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def clone_or_update(dest: Path, url: str) -> str:
    """Shallow-clone ``url`` or fast-forward an existing clone to its default branch tip."""
    if (dest / ".git").is_dir():
        _git("fetch", "--depth", "1", "origin", cwd=dest)
        _git("reset", "--hard", "origin/HEAD", cwd=dest)
        return "updated"
    dest.parent.mkdir(parents=True, exist_ok=True)
    _git("clone", "--depth", "1", url, str(dest))
    return "cloned"


def clone_at_sha(dest: Path, url: str, sha: str) -> str:
    """Check out exactly ``sha`` (detached); do nothing when already there."""
    if (dest / ".git").is_dir():
        if _git("rev-parse", "HEAD", cwd=dest) == sha:
            return "unchanged"
        _git("fetch", "--depth", "1", "origin", sha, cwd=dest)
        _git("checkout", "--detach", sha, cwd=dest)
        return "moved"
    dest.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", str(dest))
    _git("remote", "add", "origin", url, cwd=dest)
    _git("fetch", "--depth", "1", "origin", sha, cwd=dest)
    _git("checkout", "--detach", "FETCH_HEAD", cwd=dest)
    return "cloned"


def bootstrap_upstream(
    root: Path | None = None, report: Callable[[str], None] | None = None
) -> dict[str, str]:
    """Clone or update every upstream checkout; safe to re-run. Returns name -> outcome."""
    vendor = vendor_root(root)
    vendor.mkdir(parents=True, exist_ok=True)
    outcome: dict[str, str] = {}
    name, url = UNITEDSTATES_CONGRESS
    if report:
        report(f"Upstream {name}")
    outcome[name] = clone_or_update(vendor / name, url)
    for mcp, (mcp_url, sha) in MCP_PINS.items():
        if report:
            report(f"Upstream MCP {mcp}")
        outcome[f"mcp/{mcp}"] = clone_at_sha(vendor / "mcp" / mcp, mcp_url, sha)
    return outcome


# Verified 2026-12-22 against the pinned openstates-mcp commit.
OPENSTATES_MCP_REQUIREMENTS = ("fastmcp==2.13.3", "pydantic>=2.11")


def mcp_command(name: str, root: Path | None = None) -> tuple[list[str], Path]:
    """Return the argv and working folder that start one MCP server, or raise with advice."""
    if name == "census":
        raise RuntimeError(
            "The official Census MCP is disabled: it starts a second Postgres. "
            "Census facts belong in database opendiscourse on port 5434."
        )
    if name not in MCP_PINS:
        raise ValueError(f"unknown MCP server: {name} (use congress, fec or openstates)")
    dest = vendor_root(root) / "mcp" / name
    if not (dest / ".git").is_dir():
        raise RuntimeError(
            f"MCP source missing: {dest}. Run `research-db bootstrap-upstream`, "
            "then the first-use steps in docs/mcp-servers.md."
        )
    if name == "congress":
        return ["uv", "--directory", str(dest), "run", "congressmcp"], dest
    if name == "openstates":
        # The pinned clone calls FastMCP(version=...) but allows releases that lack it, so pin here.
        overrides = [arg for spec in OPENSTATES_MCP_REQUIREMENTS for arg in ("--with", spec)]
        return ["uv", "--directory", str(dest), "run", *overrides, "python", "-m", "app", "--transport", "stdio"], dest
    built = dest / "build" / "index.js"
    if not built.is_file():
        raise RuntimeError(f"FEC MCP is not built at {built}. From {dest} run: npm ci && npm run build")
    return ["node", str(built)], dest


def run_mcp(name: str, root: Path | None = None) -> int:
    """Run one MCP server over stdio, passing this process's stdin/stdout straight through."""
    argv, cwd = mcp_command(name, root)
    executable = shutil.which(argv[0])
    if executable is None:
        raise RuntimeError(f"{argv[0]} is not installed or not on PATH")
    return subprocess.run([executable, *argv[1:]], cwd=cwd, check=False).returncode

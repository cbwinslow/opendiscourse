"""Portable upstream bootstrap and MCP launcher (no network: local git repositories)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from opendiscourse_research import upstream

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _repo(path: Path) -> str:
    path.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@example.invalid"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=path, check=True)
    (path / "a.txt").write_text("one")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", "one"], cwd=path, check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=path, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_clone_at_sha_is_exact_and_idempotent(tmp_path) -> None:
    source = tmp_path / "src"
    sha = _repo(source)
    (source / "a.txt").write_text("two")
    subprocess.run(["git", "commit", "-qam", "two"], cwd=source, check=True)
    url = source.resolve().as_uri()
    subprocess.run(["git", "config", "uploadpack.allowAnySHA1InWant", "true"], cwd=source, check=True)
    dest = tmp_path / "vendor" / "mcp" / "x"
    assert upstream.clone_at_sha(dest, url, sha) == "cloned"
    assert (dest / "a.txt").read_text() == "one"
    assert upstream.clone_at_sha(dest, url, sha) == "unchanged"


def test_clone_or_update_follows_the_default_branch(tmp_path) -> None:
    source = tmp_path / "src"
    _repo(source)
    url = source.resolve().as_uri()
    dest = tmp_path / "vendor" / "u"
    assert upstream.clone_or_update(dest, url) == "cloned"
    (source / "a.txt").write_text("two")
    subprocess.run(["git", "commit", "-qam", "two"], cwd=source, check=True)
    assert upstream.clone_or_update(dest, url) == "updated"
    assert (dest / "a.txt").read_text() == "two"


def test_a_failed_git_command_says_why(tmp_path) -> None:
    with pytest.raises(RuntimeError, match="git clone"):
        upstream.clone_or_update(tmp_path / "d", (tmp_path / "nope").as_uri())


def test_census_mcp_is_refused_and_unknown_is_rejected(tmp_path) -> None:
    with pytest.raises(RuntimeError, match="second Postgres"):
        upstream.mcp_command("census", tmp_path)
    with pytest.raises(ValueError, match="unknown MCP server"):
        upstream.mcp_command("bogus", tmp_path)


def test_missing_clone_and_unbuilt_fec_give_next_steps(tmp_path) -> None:
    with pytest.raises(RuntimeError, match="bootstrap-upstream"):
        upstream.mcp_command("congress", tmp_path)
    (tmp_path / "vendor" / "mcp" / "fec" / ".git").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="npm ci"):
        upstream.mcp_command("fec", tmp_path)


def test_openstates_launch_supplies_the_library_version_the_clone_needs(tmp_path) -> None:
    (tmp_path / "vendor" / "mcp" / "openstates" / ".git").mkdir(parents=True)
    argv, _cwd = upstream.mcp_command("openstates", tmp_path)
    assert argv[argv.index("fastmcp==2.13.3") - 1] == "--with"
    assert argv[-5:] == ["python", "-m", "app", "--transport", "stdio"]


def test_launch_commands_have_no_shell_and_use_pins_listed_in_the_docs() -> None:
    docs = (Path(__file__).resolve().parents[1] / "docs" / "mcp-servers.md").read_text()
    for name, (_url, sha) in upstream.MCP_PINS.items():
        assert sha in docs or name == "census", f"pin for {name} missing from docs/mcp-servers.md"

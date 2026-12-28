"""Offline tests for reusable anchor geography linking helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent / "scripts" / "link_anchor_geographies.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("link_anchor_geographies", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_normalize_zip5_extracts_valid_prefix() -> None:
    mod = _load_module()
    assert mod.normalize_zip5("20001") == "20001"
    assert mod.normalize_zip5("20001-1234") == "20001"
    assert mod.normalize_zip5(" 02138-5555 ") == "02138"


def test_normalize_zip5_rejects_short_or_empty() -> None:
    mod = _load_module()
    assert mod.normalize_zip5(None) is None
    assert mod.normalize_zip5("") is None
    assert mod.normalize_zip5("1234") is None
    assert mod.normalize_zip5("N/A") is None

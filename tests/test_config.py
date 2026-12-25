"""Tests for portable default configuration."""

from __future__ import annotations

import unittest

from opendiscourse_research.config import Settings


class TestSettingsDefaults(unittest.TestCase):
    def test_data_root_default_is_project_relative_not_maintainer_specific(
        self,
    ) -> None:
        default = Settings.model_fields["data_root"].default
        self.assertFalse(default.startswith("/home/"))
        self.assertEqual(default, "./data-lake/opendiscourse/raw")


def test_the_bls_key_is_found_under_either_name(monkeypatch) -> None:
    for name in ("BLS_API_KEY", "BLS_TOKEN"):
        monkeypatch.delenv("BLS_API_KEY", raising=False)
        monkeypatch.delenv("BLS_TOKEN", raising=False)
        monkeypatch.setenv(name, "x")
        assert Settings(_env_file=None).bls_api_key == "x"

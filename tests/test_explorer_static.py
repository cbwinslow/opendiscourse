"""The built web pages in the repository match their source, as far as a program without Node.js can tell."""

from __future__ import annotations

import re
from pathlib import Path

from opendiscourse_research.web.api import STATIC_DIR

SOURCE = Path(__file__).parents[1] / "web/src/api.ts"


def test_the_built_pages_make_every_request_of_the_source() -> None:
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'src="/(assets/[^"]+\.js)"', index)
    assert scripts, "index.html names no script"
    built = "".join((STATIC_DIR / name).read_text(encoding="utf-8") for name in scripts)
    wanted = set(re.findall(r"/api/[a-z/-]+", SOURCE.read_text(encoding="utf-8")))
    missing = sorted(path for path in wanted if path not in built)
    assert len(wanted) > 8 and not missing, f"run `npm run build` in web/: the built pages lack {missing}"


def test_the_built_folder_holds_only_what_the_page_uses() -> None:
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert {p.name for p in (STATIC_DIR / "assets").iterdir()} == set(re.findall(r"/assets/([^\"]+)", index))

"""Find the data for a question: which datasets we hold, in which table, and which guide explains them.

Searches only files of this repository (the source list, the roadmap, the candidates, the charters, the field lists and the
guides in ``docs/datasets``), so it needs neither the network nor the database. A dataset counts as stored when its field list names a
table for at least one field, or a guide bears its name; how many rows are loaded on this machine is a question for ``research-db source-status``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .dataset_board import ROOT, _read, build_universe

TABLE = re.compile(r"\b(?:core|fact|mart|treasury|openstates_source)\.[a-z_][a-z0-9_]*")
STATES = {
    "stored": "stored", "done": "loaded, but without a field list", "partial": "partly loaded", "registered": "known, not confirmed as stored", "ready": "planned",
    "needs_source": "planned", "needs_contract": "planned", "gated": "planned", "candidate": "an idea, not checked yet", "excluded": "left out on purpose",
}


def _entries(root: Path) -> list[dict[str, Any]]:
    """One entry for each dataset the project knows, with everything written about it."""
    inventory = root / "inventory"
    described = {str(d["id"]): d | {"provider": p.get("name", "")} for p in _read(inventory / "sources.yaml").get("providers") or [] for d in p.get("datasets") or [] if d.get("id")}
    roadmap = {str(d["id"]): d for d in _read(inventory / "dataset-roadmap.yaml").get("datasets") or []}
    known = {row["id"]: row for row in build_universe(root)}
    fields = {str(listed.get("dataset") or path.stem): listed.get("fields") or [] for path in sorted((inventory / "fields").glob("*.yaml")) if (listed := _read(path))}
    charters = {str(charter.get("source_id") or path.stem): charter for path in sorted((inventory / "charters").glob("[!_]*.yaml")) if (charter := _read(path))}
    entries = []
    for dataset in sorted(known.keys() | described.keys() | fields.keys() | charters.keys()):
        source, planned, row = described.get(dataset, {}), roadmap.get(dataset, {}), known.get(dataset, {})
        mine = [{"name": str(f.get("name", "")), "tables": TABLE.findall(str(f.get("where") or ""))} for f in fields.get(dataset, []) if isinstance(f, dict)]
        state = "stored" if any(f["tables"] for f in mine) or (root / "docs" / "datasets" / f"{dataset}.md").exists() else str(row.get("state") or ("registered" if source else "planned"))
        about = " ".join(str(value) for key, value in (source | planned).items() if key not in ("id", "client", "identifiers", "status", "gate", "priority", "stage"))
        entries.append({
            "id": dataset, "title": str(source.get("title") or planned.get("title") or charters.get(dataset, {}).get("grain") or row.get("what") or dataset), "state": state,
            "about": " ".join(f"{about} {row.get('what', '')} {row.get('reason', '')} {charters.get(dataset, '')}".split()), "fields": mine,
        })
    return entries


def _guides(root: Path) -> list[dict[str, Any]]:
    out = []
    for path in sorted((root / "docs" / "datasets").glob("*.md")):
        if path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8")
        out.append({"path": str(path.relative_to(root)), "stem": path.stem, "title": text.split("\n", 1)[0].lstrip("# ").strip(), "lines": text.splitlines(), "tables": set(TABLE.findall(text))})
    return out


def find_datasets(words: list[str], root: Path = ROOT) -> dict[str, Any]:
    """Return the datasets and guides that hold every word, best first. A word matches at the start of a word."""
    wanted = [word for text in words for word in text.split()]
    if not wanted:
        raise ValueError("give at least one word, for example: poverty county")
    patterns = [re.compile(rf"(?<![a-z0-9]){re.escape(word)}", re.IGNORECASE) for word in wanted]
    guides = _guides(root)
    entries = _entries(root)
    ranked = _rank(entries, patterns, guides, len(patterns))
    in_guides = _in_guides(guides, patterns)
    needed = len(patterns)
    while not ranked and not in_guides and needed > 1:  # nothing holds every word: show what holds the most of them, and say so
        needed -= 1
        ranked = _rank(entries, patterns, guides, needed)
    return {"words": wanted, "words_matched": needed, "datasets": ranked, "guides": in_guides}


def _rank(entries: list[dict[str, Any]], patterns: list[re.Pattern[str]], guides: list[dict[str, Any]], needed: int) -> list[dict[str, Any]]:
    ranked = []
    for entry in entries:
        name = f"{entry['id'].replace('_', ' ')} {entry['title']}"
        body = f"{name} {entry['about']} " + " ".join(f["name"].replace("_", " ") for f in entry["fields"])
        if sum(bool(p.search(body)) for p in patterns) < needed:
            continue
        hits = [f for f in entry["fields"] if any(p.search(f["name"].replace("_", " ")) for p in patterns)]
        # the fields that hold the most of the words say best where to look
        hits.sort(key=lambda f: -sum(bool(p.search(f["name"].replace("_", " "))) for p in patterns))
        every_table = dict.fromkeys(t for f in entry["fields"] for t in f["tables"])
        tables = list(dict.fromkeys(t for f in hits for t in f["tables"]) or every_table)
        ranked.append(((-sum(bool(p.search(name)) for p in patterns), entry["state"] != "stored", -len(hits), entry["id"]), {
            "id": entry["id"], "title": entry["title"], "state": entry["state"], "state_means": STATES.get(entry["state"], entry["state"]),
            "fields": [f["name"] for f in hits[:5]], "tables": tables[:5],
            "guides": [g["path"] for g in guides if g["stem"] == entry["id"]] or [g["path"] for g in guides if len(g["tables"] & every_table.keys()) * 2 > len(every_table)][:3],
        }))
    return [found for _, found in sorted(ranked, key=lambda pair: pair[0])]


def _in_guides(guides: list[dict[str, Any]], patterns: list[re.Pattern[str]]) -> list[dict[str, Any]]:
    in_guides = []
    for guide in guides:
        if all(any(p.search(line) for line in guide["lines"]) for p in patterns):
            best = max(guide["lines"], key=lambda line: sum(bool(p.search(line)) for p in patterns))
            score = sum(bool(p.search(best)) for p in patterns)
            in_guides.append(((-score, guide["path"]), {"path": guide["path"], "title": guide["title"], "line": " ".join(best.split())[:300], "words_in_line": score}))
    return [found for _, found in sorted(in_guides, key=lambda pair: pair[0])]


def render_text(found: dict[str, Any], limit: int) -> str:
    """The result for a reader at the terminal."""
    out: list[str] = []
    if found["datasets"] and found["words_matched"] < len(found["words"]):
        out += [f"Nothing holds all of these words. These hold {found['words_matched']} of the {len(found['words'])}:", ""]
    for entry in found["datasets"][:limit]:
        out.append(f"{entry['id']} | {entry['title']}")
        out.append(f"    {entry['state_means']}" + (f" in {', '.join(entry['tables'])}" if entry["tables"] else ""))
        if entry["fields"]:
            out.append("    fields: " + "; ".join(name[:90] for name in entry["fields"]))
        if entry["guides"]:
            out.append("    guide: " + ", ".join(entry["guides"]))
    if found["guides"]:
        out += ["", "Guides that mention it:"]
        out += [f"    {guide['path']}: {guide['line'][:160]}" for guide in found["guides"][:limit]]
    total = len(found["datasets"])
    if not total and not found["guides"]:
        out.append(f"Nothing here holds {' and '.join(repr(w) for w in found['words'])}. Try fewer or shorter words. To search the lists that federal agencies publish: python3 scripts/search_catalogs.py search {' '.join(found['words'])}")
    else:
        out += ["", (f"{min(limit, total)} of {total} datasets. " if total else "") + "How much is loaded here: research-db source-status"]
    return "\n".join(out).strip("\n")

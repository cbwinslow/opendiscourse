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

TABLE = re.compile(r"\b(?:core|fact|mart|stage|catalog|treasury|openstates_source)\.[a-z_][a-z0-9_]*")
STATES = {
    "stored": "stored", "done": "loaded, but without a field list", "partial": "partly loaded", "registered": "known, not confirmed as stored", "ready": "planned",
    "needs_source": "planned", "needs_contract": "planned", "gated": "planned", "candidate": "an idea, not checked yet", "excluded": "left out on purpose",
}


def _field(field: dict[str, Any], whole_record: str) -> dict[str, Any]:
    """A listed field: its name, whether it is kept, and the tables its own entry names (else the table of the whole record)."""
    status = str(field.get("status") or "typed")
    tables: list[str] = []
    if status != "not_stored":
        tables = TABLE.findall(f"{field.get('where') or ''} {field.get('reason') or ''}")
        if not tables and status == "whole_record_only":
            tables = TABLE.findall(whole_record)
    return {"name": str(field.get("name", "")), "status": status, "tables": list(dict.fromkeys(tables))}


def _entries(root: Path) -> list[dict[str, Any]]:
    """One entry for each dataset the project knows, with everything written about it."""
    inventory = root / "inventory"
    described = {str(d["id"]): d | {"provider": p.get("name", "")} for p in _read(inventory / "sources.yaml").get("providers") or [] for d in p.get("datasets") or [] if d.get("id")}
    roadmap = {str(d["id"]): d for d in _read(inventory / "dataset-roadmap.yaml").get("datasets") or []}
    known = {row["id"]: row for row in build_universe(root)}
    fields = {str(listed.get("dataset") or path.stem): listed for path in sorted((inventory / "fields").glob("*.yaml")) if (listed := _read(path))}
    charters = {str(charter.get("source_id") or path.stem): charter for path in sorted((inventory / "charters").glob("[!_]*.yaml")) if (charter := _read(path))}
    entries = []
    for dataset in sorted(known.keys() | described.keys() | fields.keys() | charters.keys()):
        source, planned, row = described.get(dataset, {}), roadmap.get(dataset, {}), known.get(dataset, {})
        listed = fields.get(dataset, {})
        whole_record = str((listed.get("capture") or {}).get("whole_record") or "")
        mine = [_field(f, whole_record) for f in listed.get("fields") or [] if isinstance(f, dict)]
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
        out.append({"path": path.relative_to(root).as_posix(), "stem": path.stem, "title": text.split("\n", 1)[0].lstrip("# ").strip(), "lines": text.splitlines(), "tables": set(TABLE.findall(text))})
    return out


def find_datasets(words: list[str], root: Path = ROOT, limit: int | None = None) -> dict[str, Any]:
    """Return the datasets and guides that hold every word, best first, at most ``limit`` of each. A word matches at the start of a word."""
    wanted = [word for text in words for word in text.split()]
    if not wanted:
        raise ValueError("give at least one word, for example: poverty county")
    patterns = [re.compile(rf"(?<![a-z0-9]){re.escape(word)}", re.IGNORECASE) for word in wanted]
    guides = _guides(root)
    entries = _entries(root)
    ranked = _rank(entries, patterns, guides, len(patterns))
    in_guides = _in_guides(guides, patterns, len(patterns))
    needed = len(patterns)
    while not ranked and not in_guides and needed > 1:  # nothing holds every word: show what holds the most of them, and say so
        needed -= 1
        ranked, in_guides = _rank(entries, patterns, guides, needed), _in_guides(guides, patterns, needed)
    return {"words": wanted, "words_matched": needed, "datasets_found": len(ranked), "guides_found": len(in_guides), "datasets": ranked[:limit], "guides": in_guides[:limit]}


def _rank(entries: list[dict[str, Any]], patterns: list[re.Pattern[str]], guides: list[dict[str, Any]], needed: int) -> list[dict[str, Any]]:
    ranked = []
    for entry in entries:
        name = f"{entry['id'].replace('_', ' ')} {entry['title']}"
        body = f"{name} {entry['about']} " + " ".join(f["name"].replace("_", " ") for f in entry["fields"])
        if sum(bool(p.search(body)) for p in patterns) < needed:
            continue
        # only the fields that hold the most of the words say where to look
        scores = [sum(bool(p.search(f["name"].replace("_", " "))) for p in patterns) for f in entry["fields"]]
        hits = [f for f, score in zip(entry["fields"], scores, strict=True) if score and score == max(scores)]
        hits.sort(key=lambda f: f["status"] == "not_stored")
        every_table = dict.fromkeys(t for f in entry["fields"] for t in f["tables"])
        # a matching field whose table is not named gets none: another table of the dataset would be a wrong answer
        tables = list(dict.fromkeys(t for f in hits for t in f["tables"]) if hits else every_table)
        explained = {t for t in every_table if not t.startswith("stage.")}  # guides leave the staging tables out
        ranked.append(((-sum(bool(p.search(name)) for p in patterns), entry["state"] != "stored", -len(hits), entry["id"]), {
            "id": entry["id"], "title": entry["title"], "state": entry["state"], "state_means": STATES.get(entry["state"], entry["state"]),
            "fields": hits[:5], "tables": tables[:5],
            "guides": [g["path"] for g in guides if g["stem"] == entry["id"]] or [g["path"] for g in guides if len(g["tables"] & explained) * 2 > len(explained)][:3],
        }))
    return [found for _, found in sorted(ranked, key=lambda pair: pair[0])]


def _in_guides(guides: list[dict[str, Any]], patterns: list[re.Pattern[str]], needed: int) -> list[dict[str, Any]]:
    in_guides = []
    for guide in guides:
        if sum(any(p.search(line) for line in guide["lines"]) for p in patterns) >= needed:
            best = max(guide["lines"], key=lambda line: sum(bool(p.search(line)) for p in patterns))
            score = sum(bool(p.search(best)) for p in patterns)
            in_guides.append(((-score, guide["path"]), {"path": guide["path"], "title": guide["title"], "line": " ".join(best.split())[:300], "words_in_line": score}))
    return [found for _, found in sorted(in_guides, key=lambda pair: pair[0])]


def render_text(found: dict[str, Any]) -> str:
    """The result for a reader at the terminal."""
    out: list[str] = []
    if not found["datasets"] and not found["guides"]:
        return (f"Nothing here holds {' and '.join(repr(w) for w in found['words'])}. Try fewer or shorter words. "
                f"To search what federal agencies publish: research-db find-dataset --published {' '.join(found['words'])}")
    if found["words_matched"] < len(found["words"]):
        out += [f"Nothing holds all of these words. These hold {found['words_matched']} of the {len(found['words'])}:", ""]
    for entry in found["datasets"]:
        kept = [f["name"][:90] for f in entry["fields"] if f["status"] != "not_stored"]
        left_out = [f["name"][:90] for f in entry["fields"] if f["status"] == "not_stored"]
        out.append(f"{entry['id']} | {entry['title']}")
        out.append(f"    {entry['state_means']}" + (f" in {', '.join(entry['tables'])}" if entry["tables"] else ""))
        if kept:
            out.append("    fields: " + "; ".join(kept) + ("" if entry["tables"] else " (the field list names no table for them)"))
        if left_out:
            out.append("    fields we do not store: " + "; ".join(left_out))
        if entry["guides"]:
            out.append("    guide: " + ", ".join(entry["guides"]))
    if found["guides"]:
        out += ["", "Guides that mention it:"]
        out += [f"    {guide['path']}: {guide['line'][:160]}" for guide in found["guides"]]
    counted = f"{len(found['datasets'])} of {found['datasets_found']} datasets. " if found["datasets"] else ""
    out += ["", counted + "How much is loaded here: research-db source-status"]
    return "\n".join(out).strip("\n")


def render_published(found: dict[str, Any]) -> str:
    """Datasets of the agencies' own lists, for a reader at the terminal."""
    if not found["listed"]:
        return "The agencies' lists are not loaded here. Load them first: research-db load-dataset-lists"
    out: list[str] = []
    for entry in found["datasets"]:
        out.append(f"{entry['catalog']} | {entry['title']}")
        out.append(f"    changed {entry['modified'] or 'unknown'} | {', '.join(entry['formats']) or 'format not stated'} | keys: {', '.join(entry['join_keys']) or 'none mentioned'}")
        if address := (entry["file_urls"] or [entry["page_url"]])[0]:
            out.append(f"    {address}")
    out += ["", f"{len(found['datasets'])} of {found['found']:,} matches in {found['listed']:,} published datasets. A match is a lead: check it at the publisher."]
    return "\n".join(out).strip("\n")

"""Find Census survey figures and places by their words, and read one place over the years or all places of one kind.

A figure has the publisher's id (``B19013_001``: table and line), a place has its published ``geo_id`` (``0500000US51059``).
Averages over five years and figures of a single year are never mixed: every list says which of the two it holds.

``fact.acs_area_value`` is split into hundreds of pieces by ``table_key``. It is only read with keys looked up beforehand and
bound as values; a join would open every piece.
"""

from __future__ import annotations

import re
from typing import Any

from .queries import ReadOnlyConnection, serialize_rows

#: Summary levels people ask for, best known first. Searches list them in this order, before all other kinds of place.
LEVELS = {
    "nation": "010", "state": "040", "county": "050", "city": "160", "metro": "310", "congressional-district": "500", "zip": "860", "town": "060",
    "school-district": "970", "state-senate-district": "610", "state-house-district": "620", "puma": "795", "tract": "140", "block-group": "150",
    "region": "020", "division": "030",
}
_LEVEL_NAMES = {code: name for name, code in LEVELS.items()}
#: Levels whose code starts with the state's.
_INSIDE_A_STATE = frozenset({"040", "050", "060", "140", "150", "160", "500", "610", "620", "795", "950", "960", "970"})
WINDOWS = {"five_year": 5, "one_year": 1}
MAX_PLACES = 100_000

#: Numbers the publisher prints in place of a figure, and what they mean.
_MARKERS = {
    -999999999: "too few people were asked to show a figure",
    -888888888: "does not apply here, or is not available",
    -666666666: "too few people were asked to calculate a figure",
    -555555555: "set equal to an official count, so it has no margin of error",
    -333333333: "the median lies in the lowest or highest bracket, so it has no margin of error",
    -222222222: "too few people were asked to calculate a margin of error",
}
_FIELD = re.compile(r"[BC]\d{5}[A-Z]*(PR)?_\d{3}", re.IGNORECASE)
_TABLE = re.compile(r"[BC]\d{5}[A-Z]*", re.IGNORECASE)
_GEO_ID = re.compile(r"\w{7,9}US\w*", re.IGNORECASE)


def is_figure_id(text: str) -> bool:
    """Whether ``text`` is the id of one figure, such as ``B19013_001``."""
    return bool(_FIELD.fullmatch(text.strip()))


def is_table_id(text: str) -> bool:
    """Whether ``text`` is the id of a table, such as ``B19013``."""
    return bool(_TABLE.fullmatch(text.strip()))


def level_code(level: str) -> str:
    """The summary level of ``county`` or ``050``."""
    cleaned = level.strip().lower()
    if cleaned in LEVELS:
        return LEVELS[cleaned]
    if re.fullmatch(r"\d{3}", cleaned):
        return cleaned
    raise ValueError(f"level must be a three-digit summary level or one of {', '.join(LEVELS)}")


def _patterns(q: str) -> tuple[str, list[str]]:
    cleaned = " ".join((q or "").split())
    if not cleaned:
        raise ValueError("Search query 'q' must not be empty.")
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return cleaned, [f"%{word}%" for word in escaped.split(" ")]


def _reading(value: float | None, margin: float | None, has_margin: bool = True) -> dict[str, Any]:
    """A figure and its margin of error; the publisher's markers become empty with a note, never numbers."""
    notes = []
    if value is None:
        notes.append("could not be calculated")
    elif value in _MARKERS:
        notes.append(_MARKERS[int(value)])
        value = None
    if margin in _MARKERS:
        if value is not None:
            notes.append(_MARKERS[int(margin)])  # type: ignore[arg-type]
        margin = None
    return {"estimate": value, "margin": margin if has_margin else None, "note": "; ".join(notes) or None}


def _paths(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Each figure's label with the headings above it: ``Total, Male, Under 6 years``."""
    above: list[tuple[int, str]] = []
    found = {}
    for row in rows:
        depth, label = row["indent"] or 0, row["label"].strip().rstrip(":")
        above = [*(one for one in above if one[0] < depth), (depth, label)]
        if row["field_id"]:
            found[row["field_id"]] = ", ".join(one for _, one in above)
    return found


def _same_words(label: str) -> str:
    """A label without what changes every year, such as the year of the dollars."""
    return re.sub(r"[\W_]+", " ", re.sub(r"\b(19|20)\d\d\b", "", label.lower())).strip()


def find_figures(conn: ReadOnlyConnection, q: str, *, limit: int = 25) -> dict[str, Any]:
    """Figures whose table title and line together have every word of ``q``, or that belong to the table ``q``; from each table's newest release."""
    cleaned, words = _patterns(q)
    cap = max(1, min(limit, 200))
    table = cleaned.split("_")[0].upper() if is_figure_id(cleaned) or is_table_id(cleaned) else ""
    tables = conn.execute(
        """
        WITH newest AS (SELECT DISTINCT ON (table_id) * FROM fact.acs_area_table ORDER BY table_id, release_year DESC, window_years DESC)
        SELECT n.table_key, n.table_id, n.title, n.universe FROM newest n
        WHERE CASE WHEN %(table)s <> '' THEN n.table_id = %(table)s ELSE
            n.title ILIKE ALL (%(words)s)
            OR (SELECT concat_ws(' ', n.title, n.universe, string_agg(f.label, ' ')) FROM fact.acs_area_field f WHERE f.table_key = n.table_key) ILIKE ALL (%(words)s) END
        ORDER BY n.title ILIKE ALL (%(words)s) DESC, length(n.title), n.table_id LIMIT 100
        """, {"table": table, "words": words}).fetchall()
    keys = [row["table_key"] for row in tables]
    lines: dict[int, list[dict[str, Any]]] = {key: [] for key in keys}
    for row in conn.execute("SELECT table_key, field_id, indent, label FROM fact.acs_area_field WHERE table_key = ANY(%s) ORDER BY table_key, line", (keys,)).fetchall():
        lines[row["table_key"]].append(row)
    held: dict[str, dict[str, list[int]]] = {row["table_id"]: {name: [] for name in WINDOWS} for row in tables}
    for row in conn.execute("SELECT table_id, window_years, release_year FROM fact.acs_area_table WHERE table_id = ANY(%s) ORDER BY 1, 2, 3", (list(held),)).fetchall():
        held[row["table_id"]]["five_year" if row["window_years"] == 5 else "one_year"].append(row["release_year"])
    figures = []
    sought = cleaned.lower().split(" ")
    for row in tables:
        paths = _paths(lines[row["table_key"]])
        named_by_title = all(word in row["title"].lower() for word in sought)
        for field_id, label in list(paths.items()):
            text = f"{row['title']} {row['universe'] or ''} {label}".lower()
            if table:
                wanted = "_" not in cleaned or field_id == cleaned.upper()
            elif named_by_title:  # the title says it all: its first line is the answer, the rest is one step away
                wanted = field_id == next(iter(paths))
            else:
                wanted = all(word in text for word in sought)
            if wanted:
                figures.append({"id": field_id, "label": label, "table": row["title"], "universe": row["universe"], "lines_in_table": len(paths), "releases": held[row["table_id"]]})
    return {"query": cleaned, "figures": figures[:cap], "more": len(figures) > cap or len(tables) == 100}


def find_places(conn: ReadOnlyConnection, q: str, *, level: str | None = None, limit: int = 25) -> dict[str, Any]:
    """Whole places whose name has every word of ``q``, or whose id or official code is ``q``; the best-known kinds first.

    The newest release of each length is searched. Only when it has nothing are all older ones, for places that no longer exist.
    """
    cleaned, words = _patterns(q)
    cap = max(1, min(limit, 200))
    given = {"id": cleaned.upper(), "words": words, "level": level_code(level) if level else None, "order": list(LEVELS.values()), "cap": cap + 1}
    rows: list[dict[str, Any]] = []
    for releases in ("SELECT window_years, max(release_year) AS release_year FROM fact.acs_area_table GROUP BY 1",
                     "SELECT DISTINCT window_years, release_year FROM fact.acs_area_table"):
        rows = conn.execute(
            f"""
            SELECT * FROM (
                SELECT DISTINCT ON (a.geo_id) a.geo_id, a.name, a.sumlevel, a.release_year AS newest_release
                FROM ({releases}) r JOIN fact.acs_area a USING (window_years, release_year)
                WHERE a.component = '00' AND (%(level)s::text IS NULL OR a.sumlevel = %(level)s)
                  AND (a.name ILIKE ALL (%(words)s) OR upper(a.geo_id) = %(id)s OR split_part(a.geo_id, 'US', 2) = %(id)s)
                ORDER BY a.geo_id, a.release_year DESC
            ) found
            ORDER BY upper(geo_id) = %(id)s DESC, coalesce(array_position(%(order)s::text[], sumlevel), 99), length(name), geo_id LIMIT %(cap)s
            """, given).fetchall()
        if rows:
            break
    places = [{"geo_id": row["geo_id"], "name": row["name"], "kind": _LEVEL_NAMES.get(row["sumlevel"], f"level {row['sumlevel']}"), "newest_release": row["newest_release"]}
              for row in rows[:cap]]
    return {"query": cleaned, "places": places, "more": len(rows) > cap}


def _files(conn: ReadOnlyConnection, artifacts: set[Any]) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT remote_url, checksum_sha256, downloaded_at FROM ingest.artifact WHERE artifact_id = ANY(%s) ORDER BY 1", (sorted(artifacts, key=str),)).fetchall()
    return serialize_rows([dict(row) for row in rows])


def get_place_history(conn: ReadOnlyConnection, figure: str, geo_id: str) -> dict[str, Any] | None:
    """One figure for one place in every release we hold, five-year averages apart from single years; None when the figure or the place is unknown."""
    if not is_figure_id(figure):
        raise ValueError(f"A figure id looks like B19013_001, not {figure!r}")
    if not _GEO_ID.fullmatch(geo_id.strip()):
        raise ValueError(f"A place id looks like 0500000US51059, not {geo_id!r}")
    field, table = figure.strip().upper(), figure.strip().upper().split("_")[0]
    places = {(row["window_years"], row["release_year"]): row for row in conn.execute(
        "SELECT window_years, release_year, area_no, name, geo_id FROM fact.acs_area WHERE geo_id = %s", (geo_id.strip(),)).fetchall()}
    releases = conn.execute("SELECT DISTINCT window_years, release_year FROM fact.acs_area_table ORDER BY 1, 2").fetchall()
    tables = {(row["window_years"], row["release_year"]): row for row in conn.execute(
        "SELECT window_years, release_year, table_key, title, universe, has_margins, source_artifact_id FROM fact.acs_area_table WHERE table_id = %s", (table,)).fetchall()}
    lines: dict[int, list[dict[str, Any]]] = {row["table_key"]: [] for row in tables.values()}
    for row in conn.execute("SELECT table_key, field_id, position, indent, label FROM fact.acs_area_field WHERE table_key = ANY(%s) ORDER BY table_key, line", (list(lines),)).fetchall():
        lines[row["table_key"]].append(row)
    positions = {key: next((row["position"] for row in rows if row["field_id"] == field), None) for key, rows in lines.items()}
    if not places or not any(positions.values()):
        return None
    asked = [(key, tables[key]["table_key"], places[key]["area_no"]) for key in tables.keys() & places.keys() if positions[tables[key]["table_key"]]]
    values: dict[int, dict[str, Any]] = {}
    if asked:  # one branch with bound keys per release; see the note at the top
        branch = "SELECT %s::int AS table_key, estimates[%s] AS estimate, margins[%s] AS margin FROM fact.acs_area_value WHERE table_key = %s AND area_no = %s"
        bound = tuple(one for _, key, place in asked for one in (key, positions[key], positions[key], key, place))
        values = {row["table_key"]: row for row in conn.execute(" UNION ALL ".join([branch] * len(asked)), bound).fetchall()}
    newest = max((key for key in tables if positions[tables[key]["table_key"]]), key=lambda key: (key[1], key[0]))
    label = _paths(lines[tables[newest]["table_key"]])[field]
    result: dict[str, Any] = {name: [] for name in WINDOWS}
    for release in releases:
        at = (release["window_years"], release["release_year"])
        found, reading = tables.get(at), {"estimate": None, "margin": None, "note": None}
        if at not in places:
            reading["note"] = "this place is not in the release"
        elif found is None or not positions[found["table_key"]]:
            reading["note"] = "we hold no such figure for this release"
        elif found["table_key"] not in values:
            reading["note"] = "not published for this place"
        else:
            one = values[found["table_key"]]
            reading = _reading(one["estimate"], one["margin"], found["has_margins"])
        row = {"year": at[1], **reading, "other_label": None}
        if found and positions[found["table_key"]] and _same_words(here := _paths(lines[found["table_key"]])[field]) != _same_words(label):
            row["other_label"] = here  # the line changed its meaning, or only its wording: the reader has to look
        result["five_year" if at[0] == 5 else "one_year"].append(row)
    place = places[max(places, key=lambda key: (key[1], key[0]))]
    used = {tables[key]["source_artifact_id"] for key, *_ in asked if tables[key]["table_key"] in values}
    return {"figure": {"id": field, "label": label, "table": tables[newest]["title"], "universe": tables[newest]["universe"]},
            "place": {"geo_id": place["geo_id"], "name": place["name"]},
            "note": "each figure is in the dollars of its own release year" if "inflation" in f"{label} {tables[newest]['title']}".lower() else None, **result, "files": _files(conn, used)}


def get_figure_by_place(conn: ReadOnlyConnection, figure: str, level: str, *, year: int | None = None, window: int = 5, state: str | None = None,
                        lowest_first: bool = False, limit: int = 100) -> dict[str, Any] | None:
    """One figure for every whole place of one kind in one release, the highest first; None when we do not hold it. Places without a figure are counted apart."""
    if not is_figure_id(figure):
        raise ValueError(f"A figure id looks like B19013_001, not {figure!r}")
    if window not in WINDOWS.values():
        raise ValueError("window must be 1 or 5")
    code, field = level_code(level), figure.strip().upper()
    if state is not None and (code not in _INSIDE_A_STATE or not re.fullmatch(r"\d\d", state)):
        raise ValueError("state is a two-digit code, for kinds of place that lie inside one state")
    table = conn.execute(
        "SELECT t.release_year, t.table_key, t.title, t.universe, t.has_margins, t.source_artifact_id FROM fact.acs_area_table t JOIN fact.acs_area_field f USING (table_key) "
        "WHERE t.table_id = %s AND f.field_id = %s AND t.window_years = %s AND (%s::int IS NULL OR t.release_year = %s) ORDER BY 1 DESC LIMIT 1",
        (field.split("_")[0], field, window, year, year)).fetchone()
    if table is None:
        return None
    lines = conn.execute("SELECT field_id, indent, label FROM fact.acs_area_field WHERE table_key = %s ORDER BY line", (table["table_key"],)).fetchall()
    rows = conn.execute("SELECT geo_id, name, estimate, margin FROM fact.acs_area_numbers(%s, %s, %s, %s) WHERE %s::text IS NULL OR split_part(geo_id, 'US', 2) LIKE %s",
                        (field, table["release_year"], code, window, state, f"{state}%")).fetchall()
    read = [{"geo_id": row["geo_id"], "name": row["name"], **_reading(row["estimate"], row["margin"], table["has_margins"])} for row in rows]
    places = sorted((row for row in read if row["estimate"] is not None), key=lambda row: (row["estimate"] if lowest_first else -row["estimate"], row["geo_id"]))
    cap = max(1, min(limit, MAX_PLACES))
    return {"figure": {"id": field, "label": _paths(lines)[field], "table": table["title"], "universe": table["universe"]},
            "year": table["release_year"], "years_covered": window, "kind": _LEVEL_NAMES.get(code, f"level {code}"),
            "places": places[:cap], "places_with_a_figure": len(places), "places_without_a_figure": len(read) - len(places), "more": len(places) > cap,
            "files": _files(conn, {table["source_artifact_id"]})}

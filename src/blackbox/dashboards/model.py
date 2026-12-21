"""Metabase dashboard assets: questions (SQL files), variables, metrics, dashboards. Parsing, template rendering, validation.

The assets are plain files so they can be reviewed, versioned and tested without a running Metabase. Validation here is STATIC
(structure, consistency, evidence separation) plus an optional LIVE check that executes every question against a database
(`run_sql_validation`). Neither replaces looking at the dashboards in Metabase itself.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

import yaml

from blackbox.errors import ConfigError

HEADER_KEYS = ("question_id", "title", "description", "visualization", "variables", "metrics", "sources", "evidence_class", "caveats")
VISUALIZATIONS = ("scalar", "line", "bar", "row", "table", "pie", "scatter")
EVIDENCE_CLASSES = ("observed", "estimate", "simulated")
GRID_COLUMNS = 24
SCHEMAS = ("staging", "intermediate", "marts", "simulation")
VAR_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")
OPT_RE = re.compile(r"\[\[(.*?)\]\]", re.S)
TABLE_REF_RE = re.compile(r"\b(?:from|join)\s+((?:staging|intermediate|marts|simulation|raw)\.\w+)", re.I)
WRITE_RE = re.compile(r"\b(insert|update|delete|drop|truncate|alter|create|grant|revoke)\b", re.I)


@dataclass
class Question:
    id: str
    folder: str
    title: str
    description: str
    visualization: str
    variables: list
    metrics: list
    sources: list
    evidence_class: str
    caveats: str
    sql: str
    path: Optional[Path] = None


@dataclass
class Registry:
    questions: dict
    variables: dict
    metrics: dict
    dashboards: dict
    investigations: list = field(default_factory=list)


def _csv(value: str) -> list:
    return [v.strip() for v in value.split(",") if v.strip() and v.strip() != "-"]


def parse_question(path: Path) -> Question:
    meta, body = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^--\s*([a-z_]+):\s*(.*)$", line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        else:
            body.append(line)
    missing = [k for k in HEADER_KEYS if k not in meta]
    if missing:
        raise ConfigError(f"{path.name}: header missing {', '.join(missing)}")
    return Question(id=meta["question_id"], folder=path.parent.name, title=meta["title"], description=meta["description"],
                    visualization=meta["visualization"], variables=_csv(meta["variables"]), metrics=_csv(meta["metrics"]),
                    sources=_csv(meta["sources"]), evidence_class=meta["evidence_class"], caveats=meta["caveats"],
                    sql="\n".join(body).strip(), path=path)


def load_registry(root: Path) -> Registry:
    """Load everything under `root` = <project>/metabase, plus investigations from <project>/sql/investigations."""
    questions = {}
    for p in sorted((root / "questions").glob("*/*.sql")):
        q = parse_question(p)
        if q.id in questions:
            raise ConfigError(f"duplicate question id {q.id}")
        questions[q.id] = q
    variables = yaml.safe_load((root / "variables.yml").read_text(encoding="utf-8"))["variables"]
    metrics = yaml.safe_load((root / "metrics.yml").read_text(encoding="utf-8"))["metrics"]
    dashboards = yaml.safe_load((root / "dashboards.yml").read_text(encoding="utf-8"))["dashboards"]
    from blackbox.investigations import discover
    invs = discover(root.parent / "sql" / "investigations")
    return Registry(questions, variables, metrics, dashboards, invs)


# ------------------------------------------------------------------ template rendering (Metabase [[ ]] / {{ }} semantics)
def find_variables(sql: str) -> list:
    seen, out = set(), []
    for n in VAR_RE.findall(sql):
        if n not in seen:
            seen.add(n); out.append(n)
    return out


def _literal(value, vtype: str) -> str:
    if vtype == "number":
        float(value)  # raises on junk
        return str(value)
    if vtype == "date":
        if isinstance(value, date):
            return f"'{value.isoformat()}'"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
            raise ConfigError(f"date variable needs YYYY-MM-DD, got {value!r}")
        return f"'{value}'"
    return "'" + str(value).replace("'", "''") + "'"


def render(sql: str, values: dict, variable_defs: dict) -> str:
    """Render like Metabase: an optional [[ ... ]] block is kept only if ALL variables inside it have a value; remaining
    {{variables}} must have a value. Values are quoted by declared type (text/date quoted, number bare)."""
    def block(m):
        names = VAR_RE.findall(m.group(1))
        return m.group(1) if all(values.get(n) not in (None, "") for n in names) else ""
    out = OPT_RE.sub(block, sql)

    def sub(m):
        n = m.group(1)
        if values.get(n) in (None, ""):
            raise ConfigError(f"required variable {{{{{n}}}}} has no value")
        return _literal(values[n], variable_defs[n]["type"])
    return VAR_RE.sub(sub, out)


def normalise(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip().lower())


# ------------------------------------------------------------------ static validation
def known_relations(project_root: Path) -> set:
    """schema.model names defined by the dbt project (marts/staging/intermediate/simulation) plus the Python-written simulation tables."""
    rel = set()
    for sub, schema in (("staging", "staging"), ("intermediate", "intermediate"), ("marts", "marts"), ("simulation", "simulation")):
        for p in (project_root / "dbt" / "models" / sub).glob("*.sql"):
            rel.add(f"{schema}.{p.stem}")
    rel |= {"simulation.sim_orders", "simulation.sim_payments", "simulation.sim_settlements", "simulation.sim_refunds",
            "simulation.sim_anomaly_labels", "simulation.sim_run_metadata", "simulation.sim_detections",
            "simulation.sim_evaluation_metrics", "simulation.sim_evaluation_run"}
    return rel


def validate_question(q: Question, reg: Registry, relations: set) -> list:
    p = []
    tag = q.id
    if q.path is not None and q.path.stem != q.id:
        p.append(f"{tag}: file name must equal question_id")
    if q.visualization not in VISUALIZATIONS:
        p.append(f"{tag}: visualization {q.visualization!r} not in {VISUALIZATIONS}")
    if q.evidence_class not in EVIDENCE_CLASSES:
        p.append(f"{tag}: evidence_class {q.evidence_class!r} invalid")
    if q.evidence_class == "simulated" and not q.title.startswith("[SIMULATED]"):
        p.append(f"{tag}: simulated questions must start their title with [SIMULATED]")
    if q.evidence_class == "estimate" and not q.title.upper().startswith("ESTIMATE"):
        p.append(f"{tag}: estimate questions must start their title with ESTIMATE")
    if q.evidence_class != "simulated" and "[SIMULATED]" in q.title:
        p.append(f"{tag}: non-simulated question must not be labelled [SIMULATED]")
    if q.evidence_class == "simulated" and "SYNTHETIC" not in q.caveats:
        p.append(f"{tag}: simulated question caveats must say SYNTHETIC")
    if q.evidence_class == "estimate" and "NOT A LOSS" not in q.caveats.upper():
        p.append(f"{tag}: estimate caveats must say it is not a loss")
    if len(q.caveats) < 20 or len(q.description) < 10:
        p.append(f"{tag}: caveats/description too thin")
    if WRITE_RE.search(q.sql):
        p.append(f"{tag}: SQL must be read-only")
    if not q.sql.lower().lstrip().startswith(("select", "with")):
        p.append(f"{tag}: SQL must start with SELECT/WITH")
    # relations: no raw layer (free-text reviews live there); header sources must equal the relations actually used
    used = {m.lower() for m in TABLE_REF_RE.findall(q.sql)}
    if any(u.startswith("raw.") for u in used):
        p.append(f"{tag}: dashboards must not read the raw schema")
    for u in sorted(used):
        if u not in relations:
            p.append(f"{tag}: references unknown relation {u}")
    declared = {s.lower() for s in q.sources}
    if used != declared:
        p.append(f"{tag}: header sources {sorted(declared)} != relations used {sorted(used)}")
    if q.evidence_class == "simulated" and not all(u.startswith("simulation.") for u in used):
        p.append(f"{tag}: simulated question may read only the simulation schema")
    if q.evidence_class != "simulated" and any(u.startswith("simulation.") for u in used):
        p.append(f"{tag}: observed/estimate question must not read the simulation schema")
    # variables
    in_sql = find_variables(q.sql)
    if set(in_sql) != set(q.variables):
        p.append(f"{tag}: header variables {sorted(q.variables)} != variables in SQL {sorted(in_sql)}")
    if q.sql.count("[[") != q.sql.count("]]"):
        p.append(f"{tag}: unbalanced [[ ]] optional clause")
    optional_vars = {n for blk in OPT_RE.findall(q.sql) for n in VAR_RE.findall(blk)}
    for n in in_sql:
        d = reg.variables.get(n)
        if d is None:
            p.append(f"{tag}: variable {n} is not defined in variables.yml")
            continue
        if d.get("required") and n in optional_vars:
            p.append(f"{tag}: required variable {n} must not be inside an optional [[ ]] clause")
        if not d.get("required") and n not in optional_vars:
            p.append(f"{tag}: optional variable {n} must be inside a [[ ]] clause so the question works with no filter")
    for blk in OPT_RE.findall(q.sql):
        if not VAR_RE.search(blk):
            p.append(f"{tag}: optional clause without a variable: [[{blk.strip()[:40]}]]")
    # metrics: ids exist; canonical expression must appear verbatim
    for mid in q.metrics:
        m = reg.metrics.get(mid)
        if m is None:
            p.append(f"{tag}: unknown metric {mid}")
            continue
        if m["evidence_class"] != q.evidence_class and not (m["evidence_class"] == "observed" and q.evidence_class == "estimate"):
            p.append(f"{tag}: metric {mid} is {m['evidence_class']} but question is {q.evidence_class}")
        expr = m.get("expression")
        if expr and normalise(expr) not in normalise(q.sql):
            p.append(f"{tag}: SQL does not contain the canonical expression of {mid}: {expr}")
    return p


def validate_registry(reg: Registry, project_root: Path) -> list:
    problems = []
    relations = known_relations(project_root)
    for q in reg.questions.values():
        problems += validate_question(q, reg, relations)
    for mid, m in reg.metrics.items():
        for k in ("name", "definition", "source", "evidence_class", "caveat"):
            if not m.get(k):
                problems.append(f"metric {mid}: missing {k}")
        if m.get("evidence_class") == "simulated" and "SIMULATED" not in m["name"]:
            problems.append(f"metric {mid}: simulated metric name must contain [SIMULATED]")
    placed = set()
    for did, d in reg.dashboards.items():
        tabs = {t["key"]: t for t in d.get("tabs", [])}
        default_scope = d.get("evidence_scope", [])
        filters = d.get("filters", [])
        for f in filters:
            if f not in reg.variables:
                problems.append(f"{did}: filter {f} is not defined in variables.yml")
        used_filters = set()
        boxes: dict = {}
        first_by_tab: dict = {}
        for i, c in enumerate(d["cards"]):
            tab = c.get("tab")
            if tabs and tab not in tabs:
                problems.append(f"{did}: card {i} has tab {tab!r} not declared")
            scope = tabs[tab]["evidence_scope"] if tabs and tab in tabs else default_scope
            if not all(isinstance(c.get(k), int) and c[k] >= 0 for k in ("row", "col")) or not all(isinstance(c.get(k), int) and c[k] >= 1 for k in ("w", "h")):
                problems.append(f"{did}: card {i} has an invalid position/size")
                continue
            if c["col"] + c["w"] > GRID_COLUMNS:
                problems.append(f"{did}: card {i} exceeds the {GRID_COLUMNS}-column grid")
            for (r2, c2, w2, h2, n2) in boxes.get(tab, []):
                if c["row"] < r2 + h2 and r2 < c["row"] + c["h"] and c["col"] < c2 + w2 and c2 < c["col"] + c["w"]:
                    problems.append(f"{did}: card {i} overlaps card {n2} on tab {tab}")
            boxes.setdefault(tab, []).append((c["row"], c["col"], c["w"], c["h"], i))
            first_by_tab.setdefault(tab, c)
            if "text" in c:
                if scope == ["simulated"] and "SIMULATED" not in c["text"] and c is first_by_tab[tab]:
                    problems.append(f"{did}: first card of simulated tab {tab} must state SIMULATED")
                continue
            qid = c.get("question")
            q = reg.questions.get(qid)
            if q is None:
                problems.append(f"{did}: card {i} references unknown question {qid}")
                continue
            placed.add(qid)
            if q.evidence_class not in scope:
                problems.append(f"{did}/{tab}: question {qid} is {q.evidence_class} but the tab scope is {scope}")
            for v in q.variables:
                used_filters.add(v)
                if v not in filters:
                    problems.append(f"{did}: question {qid} uses variable {v} which is not a dashboard filter")
        for t, c in first_by_tab.items():
            if "text" not in c:
                problems.append(f"{did}: first card of tab {t} must be a caveat text card")
        for f in filters:
            if f not in used_filters:
                problems.append(f"{did}: filter {f} is not used by any card")
        for cb in d.get("click", []):
            q = reg.questions.get(cb["question"])
            if q is None:
                problems.append(f"{did}: click behaviour references unknown question {cb['question']}")
            elif cb["filter"] not in filters:
                problems.append(f"{did}: click filter {cb['filter']} is not a dashboard filter")
    for qid in reg.questions:
        if qid not in placed:
            problems.append(f"question {qid} is not placed on any dashboard")
    return problems


# ------------------------------------------------------------------ dashboard D (generated from investigation headers)
D_AREAS = {}


def investigation_dashboard(reg: Registry) -> dict:
    """Build the 'Investigation Reports' dashboard definition from the SQL investigation headers (one tab per area)."""
    tabs, cards, seen = [], [], []
    row_by_tab: dict = {}
    for inv in reg.investigations:
        area = inv.area
        if area not in seen:
            seen.append(area)
            title = area.split("_", 1)[1].replace("_", " ").title()
            scope = ["simulated"] if inv.meta["evidence_class"] == "simulated" else ["observed", "estimate"]
            tabs.append({"key": area, "name": (f"{area[:2]} {title}" + (" (SIMULATED)" if scope == ["simulated"] else "")), "evidence_scope": scope})
            banner = ("**SIMULATED investigations: SYNTHETIC ledger, never Olist.** Results require `blackbox sim generate` and a dbt build of the simulation models."
                      if scope == ["simulated"] else
                      f"**{title}: OBSERVED Olist data** (inspected public copy). Each block states the question, method, exposure calculation, affected records, assumptions, "
                      "limitations and the recommended next step; the result table is the live SQL. Exposure figures are reconciliation figures or labelled estimates, never confirmed losses.")
            cards.append({"tab": area, "text": banner, "row": 0, "col": 0, "w": 24, "h": 2})
            row_by_tab[area] = 2
        m = inv.meta
        text = (f"### {inv.id}\n**{m['title']}**  \nEvidence class: `{m['evidence_class']}`  \n\n"
                f"**Business question:** {m['business_question']}  \n**Detection methodology:** {m['methodology']}  \n"
                f"**Exposure calculation:** {m['exposure_method']}  \n**Affected records:** {m['affected_records']}  \n"
                f"**Assumptions:** {m['assumptions']}  \n**Limitations:** {m['caveats']}  \n**Recommended next step:** {m['next_step']}")
        r = row_by_tab[area]
        cards.append({"tab": area, "text": text, "row": r, "col": 0, "w": 10, "h": 9})
        cards.append({"tab": area, "investigation": inv.id, "row": r, "col": 10, "w": 14, "h": 9})
        row_by_tab[area] = r + 9
    return {"name": "D. Investigation Reports",
            "description": "One block per SQL investigation: question, methodology, exposure calculation, affected records, assumptions, limitations and next step, "
                           "with the live result. Generated from the investigation headers. Observed, estimated and simulated evidence are on separate tabs.",
            "tabs": tabs, "filters": [], "cards": cards}


# ------------------------------------------------------------------ live validation against a database
def resolve_samples(conn, reg: Registry) -> dict:
    out = {}
    for name, d in reg.variables.items():
        if "sample_sql" in d:
            row = conn.execute(d["sample_sql"]).fetchone()
            out[name] = row[0] if row else None
        else:
            out[name] = d.get("sample")
    return out


def run_sql_validation(conn, reg: Registry, only: Optional[list] = None, timeout_s: int = 60) -> list:
    """Execute every question twice against the database: with NO filters (required variables get a sample) and with ALL its
    variables set to samples. Returns dicts: question, case, status (OK/EMPTY/SKIPPED/ERROR), rows, columns, message."""
    import psycopg
    samples = resolve_samples(conn, reg)
    conn.execute(f"SET statement_timeout = '{int(timeout_s)}s'")
    conn.commit()
    results = []
    for q in reg.questions.values():
        if only and q.id not in only:
            continue
        missing = [s for s in q.sources if conn.execute("select to_regclass(%s)", (s,)).fetchone()[0] is None]
        conn.commit()
        if missing:
            results.append({"question": q.id, "case": "-", "status": "SKIPPED", "rows": None, "columns": [], "message": f"missing relation(s): {', '.join(missing)}"})
            continue
        required = {n: samples[n] for n in q.variables if reg.variables[n].get("required")}
        no_sample = [n for n, v in required.items() if v in (None, "")]
        if no_sample:
            results.append({"question": q.id, "case": "-", "status": "SKIPPED", "rows": None, "columns": [],
                            "message": f"no sample value available for required variable(s) {', '.join(no_sample)} (no matching data)"})
            continue
        cases = [("no_filters", dict(required)), ("all_filters", {n: samples[n] for n in q.variables})]
        for name, values in cases:
            if name == "all_filters" and not q.variables:
                continue
            try:
                sql = render(q.sql, values, reg.variables)
                cur = conn.execute(sql)
                rows = cur.fetchall()
                conn.commit()
                results.append({"question": q.id, "case": name, "status": "OK" if rows else "EMPTY", "rows": len(rows),
                                "columns": [d.name for d in cur.description], "message": ""})
            except (psycopg.Error, ConfigError, ValueError) as exc:
                conn.rollback()
                results.append({"question": q.id, "case": name, "status": "ERROR", "rows": None, "columns": [], "message": f"{type(exc).__name__}: {str(exc).splitlines()[0]}"})
    return results

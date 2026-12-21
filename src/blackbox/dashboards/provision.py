"""EXPERIMENTAL: create the collection, questions and dashboards in a running Metabase through its REST API.

STATUS (read this): written from documented Metabase REST behaviour and unit-tested with a FAKE client only. It has NOT been run against a
real Metabase: none could be obtained in the build environment, and Metabase has moved well past the versions whose API this was modelled on
(card/dashboard payload shapes, dashboard tabs and parameter objects change between releases). Treat the manual build sheet
(docs/dashboard_inventory.md + docs/metabase_setup.md) as the primary, supported path. By default this module only WRITES THE PAYLOADS
(dry run) so you can inspect them; `--apply` makes real API calls, prints every failing request with the server's response, and never
deletes or overwrites anything.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Optional
from urllib import error as urlerror
from urllib import request as urlrequest

from blackbox.dashboards.model import Registry, investigation_dashboard
from blackbox.errors import BlackBoxError

NS = uuid.UUID("6f1d3a52-0b5e-4d0a-9d33-0b1ac5e0b1ac")
TAG_TYPES = {"text": "text", "number": "number", "date": "date"}
PARAM_TYPES = {"text": "string/=", "number": "number/=", "date": "date/single"}


class ProvisionError(BlackBoxError):
    exit_code = 2


# ------------------------------------------------------------------ payload builders (pure functions)
def template_tags(variables: list, defs: dict, scope: str) -> dict:
    tags = {}
    for v in variables:
        d = defs[v]
        tags[v] = {"id": str(uuid.uuid5(NS, f"{scope}:{v}")), "name": v, "display-name": d["label"],
                   "type": TAG_TYPES[d["type"]], "required": bool(d.get("required", False))}
    return tags


def card_payload(title: str, description: str, display: str, sql: str, variables: list, defs: dict,
                 database_id: int, collection_id: int, scope: str) -> dict:
    return {"name": title, "description": description, "display": display, "collection_id": collection_id,
            "dataset_query": {"database": database_id, "type": "native", "native": {"query": sql, "template-tags": template_tags(variables, defs, scope)}},
            "visualization_settings": {}}


def question_description(q) -> str:
    return (f"{q.description}\n\nEvidence class: {q.evidence_class}. Sources: {', '.join(q.sources)}. Metrics: {', '.join(q.metrics) or '-'}.\n"
            f"Caveats: {q.caveats}")


def parameter_payload(name: str, defs: dict) -> dict:
    d = defs[name]
    p = {"id": name, "name": d["label"], "slug": name, "type": PARAM_TYPES[d["type"]]}
    if d.get("required"):
        p["required"] = False  # drill-down filters start empty; the cards that need them show a prompt
    if "values" in d:
        p["values_query_type"] = "list"
        p["values_source_type"] = "static-list"
        p["values_source_config"] = {"values": [[str(v)] for v in d["values"]]}
    return p


def click_settings(clicks: list, question_id: str) -> dict:
    cols = {}
    for cb in clicks:
        if cb["question"] != question_id:
            continue
        key = json.dumps(["name", cb["column"]])
        cols[key] = {"click_behavior": {"type": "crossfilter", "parameterMapping": {
            cb["filter"]: {"id": cb["filter"], "source": {"type": "column", "id": cb["column"], "name": cb["column"]},
                           "target": {"type": "parameter", "id": cb["filter"]}}}}}
    return {"column_settings": cols} if cols else {}


def dashboard_layout_payload(d: dict, card_ids: dict, reg: Registry) -> dict:
    """Tabs + dashcards. Negative ids are the placeholders Metabase expects for new tabs/dashcards."""
    tabs, tab_id = [], {}
    for i, t in enumerate(d.get("tabs", [])):
        tab_id[t["key"]] = -(i + 1)
        tabs.append({"id": tab_id[t["key"]], "name": t["name"]})
    dashcards = []
    for n, c in enumerate(d["cards"], start=1):
        base = {"id": -n, "dashboard_tab_id": tab_id.get(c.get("tab")), "row": c["row"], "col": c["col"], "size_x": c["w"], "size_y": c["h"]}
        if "text" in c:
            dashcards.append({**base, "card_id": None, "parameter_mappings": [],
                              "visualization_settings": {"virtual_card": {"name": None, "display": "text", "visualization_settings": {}, "dataset_query": {}, "archived": False},
                                                         "text": c["text"]}})
            continue
        key = c.get("question") or c.get("investigation")
        cid = card_ids[key]
        variables = reg.questions[key].variables if c.get("question") else []
        dashcards.append({**base, "card_id": cid,
                          "parameter_mappings": [{"parameter_id": v, "card_id": cid, "target": ["variable", ["template-tag", v]]} for v in variables],
                          "visualization_settings": click_settings(d.get("click", []), key) if c.get("question") else {}})
    return {"tabs": tabs, "dashcards": dashcards}


def build_plan(reg: Registry, database_id: int = 1, collection_id: int = 1) -> dict:
    """Everything that would be sent, with placeholder ids. Used for the dry run and by the tests."""
    cards, ids, nxt = {}, {}, 1
    for q in reg.questions.values():
        cards[q.id] = card_payload(q.title, question_description(q), q.visualization, q.sql, q.variables, reg.variables, database_id, collection_id, q.id)
        ids[q.id] = nxt; nxt += 1
    for inv in reg.investigations:
        title = f"{inv.id}: {inv.meta['title']}"
        desc = f"{inv.meta['business_question']}\n\nEvidence class: {inv.meta['evidence_class']}. Caveats: {inv.meta['caveats']}"
        cards[inv.id] = card_payload(title, desc, "table", inv.sql, [], reg.variables, database_id, collection_id, inv.id)
        ids[inv.id] = nxt; nxt += 1
    dashboards = {}
    defs = [(k, reg.dashboards[k]) for k in ("A_executive", "B_leakage", "C_operational")] + [("D_investigation_reports", investigation_dashboard(reg))]
    for did, d in defs:
        dashboards[did] = {"create": {"name": d["name"], "description": " ".join(d["description"].split()), "collection_id": collection_id,
                                      "parameters": [parameter_payload(f, reg.variables) for f in d.get("filters", [])]},
                           "layout": dashboard_layout_payload(d, ids, reg)}
    return {"cards": cards, "card_order": list(cards), "dashboards": dashboards}


# ------------------------------------------------------------------ HTTP client + orchestration
class MetabaseClient:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")
        self.token: Optional[str] = None

    def request(self, method: str, path: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urlrequest.Request(self.base + path, data=data, method=method, headers={"Content-Type": "application/json"})
        if self.token:
            req.add_header("X-Metabase-Session", self.token)
        try:
            with urlrequest.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode() or "null"
                return json.loads(raw)
        except urlerror.HTTPError as exc:
            raise ProvisionError(f"{method} {path} -> HTTP {exc.code}: {exc.read().decode(errors='replace')[:600]}") from exc
        except urlerror.URLError as exc:
            raise ProvisionError(f"cannot reach Metabase at {self.base}: {exc.reason}. Is it running (docker compose --profile bi up -d)?") from exc

    def login(self, user: str, password: str) -> None:
        self.token = self.request("POST", "/api/session", {"username": user, "password": password})["id"]


def _items(resp):
    return resp.get("data", resp) if isinstance(resp, dict) else resp


def provision(reg: Registry, client, *, database_name: str, db_details: dict, collection_name: str, log=print) -> dict:
    """Create (never delete/overwrite) the database connection, collection, cards and dashboards. Returns created ids."""
    props = client.request("GET", "/api/session/properties")
    log(f"Metabase version reported: {props.get('version', {}).get('tag', 'unknown')} (this tool was modelled on older API behaviour; failures are reported verbatim)")
    dbs = _items(client.request("GET", "/api/database"))
    db = next((d for d in dbs if d.get("name") == database_name), None)
    if db is None:
        db = client.request("POST", "/api/database", {"engine": "postgres", "name": database_name, "details": db_details, "is_full_sync": True})
        log(f"created database connection '{database_name}' (id {db['id']})")
    else:
        log(f"database connection '{database_name}' already exists (id {db['id']}); reusing")
    cols = client.request("GET", "/api/collection")
    col = next((c for c in cols if c.get("name") == collection_name), None) or client.request("POST", "/api/collection", {"name": collection_name})
    plan = build_plan(reg, database_id=db["id"], collection_id=col["id"])
    ids = {}
    for key in plan["card_order"]:
        created = client.request("POST", "/api/card", plan["cards"][key])
        ids[key] = created["id"]
    log(f"created {len(ids)} questions")
    # re-key the layout payloads with the REAL card ids
    out = {}
    for did, spec in plan["dashboards"].items():
        dash = client.request("POST", "/api/dashboard", spec["create"])
        layout = spec["layout"]
        placeholder_to_real = {plan_id: ids[k] for k, plan_id in zip(plan["card_order"], range(1, len(plan["card_order"]) + 1))}
        for dc in layout["dashcards"]:
            if dc["card_id"] is not None:
                real = placeholder_to_real[dc["card_id"]]
                for pm in dc["parameter_mappings"]:
                    pm["card_id"] = real
                dc["card_id"] = real
        client.request("PUT", f"/api/dashboard/{dash['id']}", layout)
        out[did] = dash["id"]
        log(f"created dashboard '{spec['create']['name']}' (id {dash['id']}) with {len(layout['dashcards'])} cards")
    return {"database_id": db["id"], "collection_id": col["id"], "cards": ids, "dashboards": out}


def provision_main(args, settings, reg: Registry) -> int:
    payload_dir = Path(args.payload_dir) if args.payload_dir else settings.reports_dir / "metabase_payloads"
    if not args.apply:
        plan = build_plan(reg)
        (payload_dir / "cards").mkdir(parents=True, exist_ok=True)
        (payload_dir / "dashboards").mkdir(parents=True, exist_ok=True)
        for k, v in plan["cards"].items():
            (payload_dir / "cards" / f"{k}.json").write_text(json.dumps(v, indent=2), encoding="utf-8")
        for k, v in plan["dashboards"].items():
            (payload_dir / "dashboards" / f"{k}.json").write_text(json.dumps(v, indent=2), encoding="utf-8")
        print(f"DRY RUN: wrote {len(plan['cards'])} card payloads and {len(plan['dashboards'])} dashboard payloads to {payload_dir}")
        print("Nothing was sent to Metabase. Use --apply to call the API (EXPERIMENTAL, untested against a live Metabase).")
        return 0
    user = args.user or os.environ.get("METABASE_USER")
    password = args.password or os.environ.get("METABASE_PASSWORD")
    reader = args.reader_user or os.environ.get("METABASE_READER_USER", "metabase_reader")
    reader_pw = os.environ.get("METABASE_READER_PASSWORD")
    if not (user and password and reader_pw):
        raise ProvisionError("--apply needs METABASE_USER, METABASE_PASSWORD (Metabase admin) and METABASE_READER_PASSWORD (read-only database role) in the environment.")
    client = MetabaseClient(args.url)
    client.login(user, password)
    details = {"host": args.db_host, "port": args.db_port, "dbname": args.db_name, "user": reader, "password": reader_pw, "ssl": False}
    result = provision(reg, client, database_name=args.database_name, db_details=details, collection_name=args.collection)
    payload_dir.mkdir(parents=True, exist_ok=True)
    (payload_dir / "provision_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Done. Ids written to {payload_dir / 'provision_result.json'}")
    return 0

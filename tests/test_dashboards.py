"""Metabase assets: parsing, Metabase-style template rendering, validation (incl. that it CATCHES planted mistakes),
evidence separation, metric consistency, generated docs and the (fake-client) provisioning plan."""
import copy
import json
import re
from pathlib import Path

import pytest

from blackbox.dashboards import model as M
from blackbox.dashboards import provision as P
from blackbox.dashboards.inventory import render_dashboard_inventory, render_metric_glossary, write_inventory_docs
from blackbox.errors import ConfigError

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def reg():
    return M.load_registry(ROOT / "metabase")


def problems(reg):
    return M.validate_registry(reg, ROOT)


# ---------------------------------------------------------------- the shipped assets
def test_shipped_assets_pass_static_validation(reg):
    assert problems(reg) == []


def test_asset_inventory_counts(reg):
    assert len(reg.questions) == 59
    assert {q.folder for q in reg.questions.values()} == {"A_executive", "B_leakage", "C_operational"}
    d = M.investigation_dashboard(reg)
    invs = [c for c in d["cards"] if "investigation" in c]
    assert len(invs) == 29 == len(reg.investigations)
    assert len([c for c in d["cards"] if "text" in c]) == 29 + len(d["tabs"])        # one description per investigation + one banner per tab
    assert [t["name"].endswith("(SIMULATED)") for t in d["tabs"]].count(True) == 1    # exactly one simulated tab


def test_four_dashboards_with_expected_tabs(reg):
    assert set(reg.dashboards) == {"A_executive", "B_leakage", "C_operational"}
    assert [t["key"] for t in reg.dashboards["B_leakage"]["tabs"]] == ["observed", "simulated"]
    assert len(reg.dashboards["C_operational"]["tabs"]) == 4


def test_no_question_reads_the_raw_schema_or_writes(reg):
    for q in reg.questions.values():
        assert "raw." not in q.sql.lower(), q.id
        assert not M.WRITE_RE.search(q.sql), q.id


def test_every_variable_defined_and_every_question_works_without_filters(reg):
    for q in reg.questions.values():
        values = {n: "x" for n in q.variables if reg.variables[n].get("required")}
        sql = M.render(q.sql, values, reg.variables)       # must render with no optional filter set
        assert "{{" not in sql and "[[" not in sql, q.id


# ---------------------------------------------------------------- evidence separation (the key requirement)
def test_simulated_and_observed_never_share_a_tab(reg):
    for did, d in reg.dashboards.items():
        tabs = {t["key"]: t for t in d.get("tabs", [])}
        for c in d["cards"]:
            if "question" not in c:
                continue
            q = reg.questions[c["question"]]
            scope = tabs[c["tab"]]["evidence_scope"] if tabs else d["evidence_scope"]
            assert (q.evidence_class == "simulated") == (scope == ["simulated"]), (did, c["question"])


def test_simulated_variables_cannot_couple_to_observed_filters(reg):
    sim_vars = {v for q in reg.questions.values() if q.evidence_class == "simulated" for v in q.variables}
    obs_vars = {v for q in reg.questions.values() if q.evidence_class != "simulated" for v in q.variables}
    assert sim_vars and sim_vars.isdisjoint(obs_vars), sim_vars & obs_vars


def test_simulated_questions_are_labelled_everywhere(reg):
    sim = [q for q in reg.questions.values() if q.evidence_class == "simulated"]
    assert len(sim) == 6
    for q in sim:
        assert q.title.startswith("[SIMULATED]") and "SYNTHETIC" in q.caveats and all(s.startswith("simulation.") for s in q.sources)
    assert not [q for q in reg.questions.values() if q.evidence_class != "simulated" and any(s.startswith("simulation.") for s in q.sources)]
    sim_banner = next(c for c in reg.dashboards["B_leakage"]["cards"] if c.get("tab") == "simulated")
    assert "SIMULATED" in sim_banner["text"] and "NOT OLIST" in sim_banner["text"].upper() and "synthetic currency units" in sim_banner["text"]


def test_exposure_is_never_called_a_loss(reg):
    for q in reg.questions.values():
        text = (q.title + " " + q.description).lower()
        assert "financial loss" not in text.replace("not a financial loss", "").replace("not financial losses", ""), q.id
    a13 = reg.questions["A13_observed_exposure_table"]
    assert "NOT A LOSS" in a13.title.upper() and "NOT FINANCIAL LOSSES" in a13.caveats.upper()
    est = reg.questions["A14_estimate_canceled_potential_value"]
    assert est.evidence_class == "estimate" and est.title.startswith("ESTIMATE") and "NOT A LOSS" in est.caveats.upper()


def test_every_observed_dashboard_opens_with_an_observed_banner(reg):
    for did in ("A_executive", "C_operational"):
        first = reg.dashboards[did]["cards"][0]
        assert "text" in first and "OBSERVED" in first["text"].upper()


# ---------------------------------------------------------------- metric consistency
def test_canonical_metric_expressions_appear_verbatim_in_every_user(reg):
    used = set()
    for q in reg.questions.values():
        for mid in q.metrics:
            expr = reg.metrics[mid].get("expression")
            if expr:
                assert M.normalise(expr) in M.normalise(q.sql), (q.id, mid)
                used.add(mid)
    # no dead definitions: every canonical expression in the registry is used (and therefore enforced) by at least one question
    assert used == {k for k, v in reg.metrics.items() if v.get("expression")}


def test_no_variant_of_a_percentage_metric_is_hand_rolled(reg):
    """If a question computes `100.0 * <numerator>` of a registered percentage metric it must use the FULL canonical expression
    (e.g. not a version that forgets nullif or uses a different denominator)."""
    for mid, m in reg.metrics.items():
        expr = m.get("expression") or ""
        if not expr.startswith("100.0 *"):
            continue
        numerator = M.normalise(expr).split("/")[0].strip()          # e.g. 100.0 * sum(canceled_orders)
        for q in reg.questions.values():
            sql = M.normalise(q.sql)
            if numerator in sql:
                assert M.normalise(expr) in sql, f"{q.id} computes a variant of {mid}"


def test_metric_ids_in_registry_are_unique_and_documented(reg):
    for mid, m in reg.metrics.items():
        assert re.fullmatch(r"[MS]_[A-Z_]+", mid)
        assert m["definition"] and m["caveat"] and m["source"]
        assert (mid.startswith("S_")) == (m["evidence_class"] == "simulated")


# ---------------------------------------------------------------- Metabase template rendering semantics
DEFS = {"d": {"type": "date"}, "s": {"type": "text"}, "n": {"type": "number"}}


def test_optional_clause_dropped_when_any_variable_unset():
    sql = "select 1 where 1=1 [[and a = {{s}}]] [[and b >= {{d}}::date and c = {{s}}]]"
    assert M.render(sql, {}, DEFS).split() == ["select", "1", "where", "1=1"]
    out = M.render(sql, {"s": "SP"}, DEFS)
    assert "a = 'SP'" in out and "b >=" not in out                      # second clause needs BOTH d and s
    out = M.render(sql, {"s": "SP", "d": "2017-05-01"}, DEFS)
    assert "b >= '2017-05-01'::date and c = 'SP'" in out


def test_values_are_quoted_by_type_and_injection_is_neutralised():
    assert M.render("x {{n}}", {"n": 30}, DEFS) == "x 30"
    out = M.render("x = {{s}}", {"s": "a'; drop table raw.olist_orders; --"}, DEFS)
    assert out == "x = 'a''; drop table raw.olist_orders; --'"           # the quote is doubled: stays one string literal


def test_bad_values_and_missing_required_variables_are_rejected():
    with pytest.raises(ConfigError):
        M.render("x {{s}}", {}, DEFS)
    with pytest.raises(ConfigError):
        M.render("x {{d}}", {"d": "01/05/2017"}, DEFS)
    with pytest.raises(ValueError):
        M.render("x {{n}}", {"n": "30; drop"}, DEFS)


# ---------------------------------------------------------------- the validator catches planted mistakes
def mutated(reg, fn):
    r = copy.deepcopy(reg)
    fn(r)
    return problems(r)


def has(probs, needle):
    return any(needle in p for p in probs)


def test_validator_catches_an_observed_question_on_the_simulated_tab(reg):
    def f(r):
        r.dashboards["B_leakage"]["cards"].append({"tab": "simulated", "question": "B03_findings_queue", "row": 40, "col": 0, "w": 24, "h": 4})
    assert has(mutated(reg, f), "tab scope")


def test_validator_catches_a_simulated_question_on_an_observed_dashboard(reg):
    def f(r):
        r.dashboards["A_executive"]["cards"].append({"question": "S04_sim_evaluation_metrics", "row": 50, "col": 0, "w": 12, "h": 4})
    probs = mutated(reg, f)
    assert has(probs, "scope") or has(probs, "not a dashboard filter")


def test_validator_catches_a_drifted_metric_expression(reg):
    def f(r):
        q = r.questions["A08_cancellation_rate"]
        q.sql = q.sql.replace("nullif(sum(orders), 0)", "sum(orders)")
    assert has(mutated(reg, f), "canonical expression")


def test_validator_catches_undeclared_unused_and_required_variables(reg):
    def f(r):
        r.questions["A01_total_orders"].variables = ["start_date", "end_date"]
    assert has(mutated(reg, f), "header variables")

    def g(r):
        q = r.questions["B07_order_findings"]
        q.sql = q.sql.replace("where order_id = {{order_id}}", "where 1 = 1 [[and order_id = {{order_id}}]]")
    assert has(mutated(reg, g), "required variable order_id must not be inside")

    def h(r):
        q = r.questions["A01_total_orders"]
        q.sql = q.sql.replace("[[and customer_state = {{customer_state}}]]", "and customer_state = {{customer_state}}")
    assert has(mutated(reg, h), "must be inside a [[ ]] clause")


def test_validator_catches_raw_schema_and_unknown_relations(reg):
    def f(r):
        q = r.questions["A01_total_orders"]
        q.sql = q.sql.replace("marts.mart_monthly_kpis", "raw.olist_orders")
    probs = mutated(reg, f)
    assert has(probs, "raw schema") and has(probs, "unknown relation")

    def g(r):
        q = r.questions["A01_total_orders"]
        q.sql = q.sql.replace("marts.mart_monthly_kpis", "marts.mart_does_not_exist")
    assert has(mutated(reg, g), "unknown relation")


def test_validator_catches_layout_errors(reg):
    def overlap(r):
        r.dashboards["A_executive"]["cards"].append({"question": "A01_total_orders", "row": 3, "col": 0, "w": 4, "h": 3})
    assert has(mutated(reg, overlap), "overlaps")

    def wide(r):
        r.dashboards["A_executive"]["cards"][1]["col"] = 22
    assert has(mutated(reg, wide), "24-column grid")


def test_validator_catches_missing_labels_and_orphans(reg):
    def f(r):
        r.questions["S02_sim_findings_by_rule"].title = "Findings by rule"
    assert has(mutated(reg, f), "[SIMULATED]")

    def g(r):
        r.dashboards["A_executive"]["cards"] = [c for c in r.dashboards["A_executive"]["cards"] if c.get("question") != "A25_top_sellers"]
    assert has(mutated(reg, g), "not placed on any dashboard")

    def h(r):
        r.dashboards["A_executive"]["filters"].append("order_status")
    assert has(mutated(reg, h), "not used by any card")


def test_validator_catches_a_non_loss_claim_missing_from_an_estimate(reg):
    def f(r):
        r.questions["A14_estimate_canceled_potential_value"].caveats = "Some caveat text that is long enough but silent."
    assert has(mutated(reg, f), "not a loss")


# ---------------------------------------------------------------- generated documentation
def test_generated_docs_are_up_to_date(reg):
    assert write_inventory_docs(ROOT, reg, check=True) == []


def test_glossary_and_inventory_content(reg):
    g, inv = render_metric_glossary(reg), render_dashboard_inventory(reg)
    for mid in reg.metrics:
        assert f"`{mid}`" in g
    assert "NOT yet deployed" in inv or "NOT yet deployed".lower() in inv.lower()
    for q in reg.questions:
        assert q in inv
    for i in reg.investigations:
        assert i.id in inv
    assert "Tab: SIMULATED (synthetic ledger)" in inv


# ---------------------------------------------------------------- experimental provisioning (FAKE client; never run against Metabase)
def test_plan_payloads_are_internally_consistent(reg):
    plan = P.build_plan(reg)
    assert len(plan["cards"]) == 59 + 29 and len(plan["dashboards"]) == 4
    for key, c in plan["cards"].items():
        tags = c["dataset_query"]["native"]["template-tags"]
        assert set(tags) == set(M.find_variables(c["dataset_query"]["native"]["query"])), key
        assert c["dataset_query"]["type"] == "native" and c["display"] in M.VISUALIZATIONS
    for did, spec in plan["dashboards"].items():
        param_ids = {p["id"] for p in spec["create"]["parameters"]}
        for dc in spec["layout"]["dashcards"]:
            for pm in dc["parameter_mappings"]:
                assert pm["parameter_id"] in param_ids and pm["target"][0] == "variable"
            assert dc["id"] < 0 and dc["size_x"] >= 1 and dc["col"] + dc["size_x"] <= 24
        assert [t["id"] for t in spec["layout"]["tabs"]] == sorted((t["id"] for t in spec["layout"]["tabs"]), reverse=True) or not spec["layout"]["tabs"]


def test_drill_through_click_behaviour_targets_declared_filters(reg):
    plan = P.build_plan(reg)
    b = plan["dashboards"]["B_leakage"]
    ids = {p["id"] for p in b["create"]["parameters"]}
    seen = 0
    for dc in b["layout"]["dashcards"]:
        for col, cfg in dc["visualization_settings"].get("column_settings", {}).items():
            mapping = cfg["click_behavior"]["parameterMapping"]
            assert set(mapping) <= ids
            seen += 1
    assert seen == len(reg.dashboards["B_leakage"]["click"])


class FakeClient:
    def __init__(self):
        self.calls = []
        self.n = 100

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        self.n += 1
        if path == "/api/session/properties":
            return {"version": {"tag": "v0.0-fake"}}
        if method == "GET" and path == "/api/database":
            return {"data": []}
        if method == "GET" and path == "/api/collection":
            return []
        return {"id": self.n}


def test_provision_sequence_with_fake_client_replaces_placeholder_ids(reg):
    c = FakeClient()
    logs = []
    out = P.provision(reg, c, database_name="DB", db_details={"host": "postgres"}, collection_name="BlackBox", log=logs.append)
    methods = [(m, p) for m, p, _ in c.calls]
    assert methods[:5] == [("GET", "/api/session/properties"), ("GET", "/api/database"), ("POST", "/api/database"), ("GET", "/api/collection"), ("POST", "/api/collection")]
    assert sum(1 for m, p in methods if (m, p) == ("POST", "/api/card")) == 88
    assert sum(1 for m, p in methods if (m, p) == ("POST", "/api/dashboard")) == 4 and sum(1 for m, p in methods if m == "PUT") == 4
    real_card_ids = set(out["cards"].values())
    for m, p, body in c.calls:
        if m == "PUT":
            for dc in body["dashcards"]:
                assert dc["card_id"] is None or dc["card_id"] in real_card_ids, "placeholder card id leaked into the request"
                assert all(pm["card_id"] in real_card_ids for pm in dc["parameter_mappings"])
    assert any("v0.0-fake" in l for l in logs)


def test_dry_run_writes_payloads_and_never_calls_the_api(reg, tmp_path, monkeypatch):
    class Args:
        apply = False
        payload_dir = str(tmp_path)

    class S:
        reports_dir = tmp_path

    monkeypatch.setattr(P.urlrequest, "urlopen", lambda *a, **k: pytest.fail("dry run must not touch the network"))
    assert P.provision_main(Args, S, reg) == 0
    assert len(list((tmp_path / "cards").glob("*.json"))) == 88 and len(list((tmp_path / "dashboards").glob("*.json"))) == 4
    json.loads((tmp_path / "dashboards" / "B_leakage.json").read_text())


def test_apply_requires_credentials_and_experimental_status_is_stated(reg, monkeypatch):
    class Args:
        apply = True
        user = None
        password = None
        reader_user = None
        payload_dir = None
        url = "http://localhost:3000"

    for k in ("METABASE_USER", "METABASE_PASSWORD", "METABASE_READER_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(P.ProvisionError, match="METABASE_USER"):
        P.provision_main(Args, type("S", (), {"reports_dir": Path(".")}), reg)
    doc = " ".join(P.__doc__.split())
    assert "NOT been run against a real Metabase" in doc and "EXPERIMENTAL" in doc

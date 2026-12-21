"""Documentation quality gate: links resolve, Mermaid diagrams are well formed, required documents exist,
quoted counts agree with the code, and honesty statements have not been dropped."""
import re
from pathlib import Path

import pytest

from blackbox.dashboards import model as M

ROOT = Path(__file__).resolve().parents[1]
MD_FILES = [ROOT / "README.md", ROOT / "PHASE3_HANDOVER.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "data" / "README.md"]
REQUIRED_DOCS = ["architecture", "dashboards", "dashboard_inventory", "metric_glossary", "investigation_methodology", "provenance_and_simulation",
                 "setup_windows", "docker_postgres", "metabase_setup", "troubleshooting", "limitations", "demo_walkthrough", "case_study",
                 "screenshot_checklist", "final_validation_checklist", "phase3", "phase3_verification", "methodology", "data_verification"]


def strip_code_and_comments(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return re.sub(r"```.*?```", "", text, flags=re.S)


def test_required_documents_exist():
    missing = [d for d in REQUIRED_DOCS if not (ROOT / "docs" / f"{d}.md").is_file()]
    assert missing == []
    assert (ROOT / "PHASE3_HANDOVER.md").is_file() and (ROOT / "docs" / "images" / "README.md").is_file()


@pytest.mark.parametrize("md", MD_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_local_links_and_images_resolve(md):
    text = strip_code_and_comments(md.read_text(encoding="utf-8"))
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        path = (md.parent / target.split("#")[0]).resolve()
        assert path.exists(), f"{md.name}: broken link -> {target}"


def test_no_active_screenshot_images_because_none_exist():
    """Screenshots cannot exist yet; any non-commented image reference would be a broken or fabricated image."""
    for md in MD_FILES:
        text = re.sub(r"<!--.*?-->", "", md.read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        assert not re.findall(r"!\[[^\]]*\]\([^)]+\)", text), f"{md.name} embeds an image that cannot exist yet"
    assert not [p for p in (ROOT / "docs" / "images").iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif")]


def test_mermaid_blocks_are_well_formed():
    blocks = 0
    for md in MD_FILES:
        for body in re.findall(r"```mermaid\n(.*?)```", md.read_text(encoding="utf-8"), flags=re.S):
            blocks += 1
            first = body.strip().splitlines()[0].strip()
            assert re.match(r"^(flowchart|graph|sequenceDiagram|erDiagram|classDiagram|stateDiagram)", first), (md.name, first)
            if first.startswith(("flowchart", "graph")):
                assert len(re.findall(r"^\s*subgraph\b", body, flags=re.M)) == len(re.findall(r"^\s*end\s*$", body, flags=re.M)), f"{md.name}: unbalanced subgraph/end"
            assert body.count("[") == body.count("]") and body.count("(") == body.count(")") and body.count('"') % 2 == 0, f"{md.name}: unbalanced brackets or quotes"
    assert blocks >= 6


def test_quoted_counts_agree_with_the_code():
    reg = M.load_registry(ROOT / "metabase")
    n_q, n_inv = len(reg.questions), len(reg.investigations)
    assert (n_q, n_inv) == (59, 29)
    for md in (ROOT / "README.md", ROOT / "docs" / "phase3.md", ROOT / "docs" / "dashboards.md", ROOT / "docs" / "architecture.md", ROOT / "PHASE3_HANDOVER.md"):
        text = md.read_text(encoding="utf-8")
        for n in re.findall(r"\b(\d+) (?:SQL )?questions\b", text):
            assert int(n) in (n_q, n_q + n_inv), f"{md.name} says {n} questions"
        for n in re.findall(r"\b(\d+) (?:SQL )?investigations\b", text):
            assert int(n) == n_inv, f"{md.name} says {n} investigations"
    assert "four" in (ROOT / "README.md").read_text().lower() and len(reg.dashboards) + 1 == 4


def test_honesty_statements_are_present():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "not yet been built or viewed in Metabase" in readme and "[PLACEHOLDER]" in readme and "NOT a loss" in readme
    lim = (ROOT / "docs" / "limitations.md").read_text(encoding="utf-8")
    assert "not deployed" in lim.lower() and "refunds, settlements, costs" in lim
    prov = (ROOT / "docs" / "provenance_and_simulation.md").read_text(encoding="utf-8")
    assert "never BRL" in prov and "never read the label table" in prov
    mb = (ROOT / "docs" / "metabase_setup.md").read_text(encoding="utf-8")
    assert "have not been built or viewed" in mb and "never been run against a real Metabase" in mb
    scripts = (ROOT / "scripts" / "validate-all.ps1").read_text(encoding="utf-8")
    assert "NOT TESTED ON WINDOWS" in scripts
    inv = (ROOT / "docs" / "dashboard_inventory.md").read_text(encoding="utf-8")
    assert "NOT yet deployed" in inv


def test_no_credentials_in_tracked_templates():
    env = (ROOT / ".env.example").read_text()
    assert "change_me" in env and not re.search(r"PASSWORD=(?!change_me)\S+", env)
    for p in list((ROOT / "docs").glob("*.md")) + [ROOT / "README.md", ROOT / "PHASE3_HANDOVER.md"]:
        assert "sandbox_only_pw" not in p.read_text(encoding="utf-8") and "reader_sandbox_pw" not in p.read_text(encoding="utf-8"), p.name


def test_final_packaging_rules_in_gitignore():
    gi = (ROOT / ".gitignore").read_text()
    for needle in (".env", "data/raw/*", "reports/*", "dbt/target/", "__pycache__/", ".venv/"):
        assert needle in gi, needle

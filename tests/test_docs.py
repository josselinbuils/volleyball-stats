import importlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted([*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob("benchmarks/**/*.md")])
# The page's own names and keys, spelled as a module's would be.
PAGE = {"match.zoomed", "film.telemetry", "review.shortcuts"}
MODULES = {p.stem for p in (ROOT / "src/volleyball_stats").glob("*.py")} - {"__init__"}
# The log and the history tell of code as it was then.
CURRENT = [p for p in PAGES if p.name not in ("history.md", "corrections_log.md", "social.md", "easier.md") and "benchmarks" not in p.parts]


def prose(path: Path) -> str:
    return re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)


def anchors(path: Path) -> list[str]:
    """A page's headings as GitHub links to them."""
    return [re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-") for title in re.findall(r"^#+ (.+)$", prose(path), re.M)]


def links(path: Path) -> list[str]:
    return [t for t in re.findall(r"\]\(([^)\s]+)\)", prose(path)) if not re.match(r"[a-z]+:", t)]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_lead_somewhere(page):
    for target in links(page):
        name, _, anchor = target.partition("#")
        to = (page.parent / name).resolve() if name else page
        assert to.exists(), target
        if anchor and to.suffix == ".md":
            assert anchor in anchors(to), target


def test_a_page_contents_name_every_section():
    for page in ROOT.glob("docs/*.md"):
        listed = [t[1:] for t in re.findall(r"^- \[.+\]\((#[^)]+)\)$", prose(page), re.M)]
        if listed:
            sections = [re.sub(r"[^\w\- ]", "", t.strip().lower()).replace(" ", "-") for t in re.findall(r"^## (.+)$", prose(page), re.M)]
            assert listed == sections, page.name


def test_the_docs_index_links_every_page():
    listed = links(ROOT / "docs/README.md")
    assert [p.name for p in ROOT.glob("docs/*.md") if p.name != "README.md" and p.name not in listed] == []


def test_code_named_exists():
    missing = []
    for page in CURRENT:
        for module, name in re.findall(r"`(\w+)\.([A-Za-z_]\w*)(?:\(\))?`", prose(page)):
            if module in MODULES and f"{module}.{name}" not in PAGE and name not in ("py", "js", "json", "jsonl", "csv", "npz", "png", "sh", "ps1") and not hasattr(importlib.import_module(f"volleyball_stats.{module}"), name):
                missing.append(f"{page.name}: {module}.{name}")
    assert missing == []

"""Keep deprecated notebook terminology out of public documentation."""

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]

# These are literal REST routes retained in the architecture and API references.
ALLOWED_REST_WIRE_PATHS = (
    "/api/dthread/{thread_id}/cell",
    "/api/dthread/{thread_id}/df/block/{block_id}/arrow",
    "/api/dthread/create",
    "/api/dthreads/{thread_id}/active-skills/{skill_ref}",
    "/api/dthreads/{thread_id}/active-skills",
)
DEPRECATED_TERMS = re.compile(r"datathreads?|dthreads?", re.IGNORECASE)
# Product branding is "Louie.ai" on first mention and "Louie" thereafter.
# Lowercase ``louieai`` (the Python package/import name) is intentionally unaffected.
FORBIDDEN_BRANDING = re.compile(
    r"\b(?:LouieAI|LOUIEAI|Louie AI|LOUIE\.AI|L\.O\.U\.I\.E)\b"
)


def _docs_sources():
    yield from sorted((REPO / "docs").rglob("*.md"))
    yield from sorted((REPO / "docs").rglob("*.ipynb"))
    yield REPO / "README.md"


def _branding_sources():
    yield from _docs_sources()
    yield REPO / "mkdocs.yml"


@pytest.mark.parametrize(
    "path", list(_docs_sources()), ids=lambda path: str(path.relative_to(REPO))
)
def test_docs_use_notebook_terminology(path: Path):
    text = path.read_text(encoding="utf-8")
    for route in ALLOWED_REST_WIRE_PATHS:
        text = re.sub(re.escape(route), "", text, flags=re.IGNORECASE)

    matches = sorted({match.group(0) for match in DEPRECATED_TERMS.finditer(text)})
    assert not matches, (
        f"{path.relative_to(REPO)} uses deprecated notebook terminology: {matches}"
    )


@pytest.mark.parametrize(
    "path", list(_branding_sources()), ids=lambda path: str(path.relative_to(REPO))
)
def test_docs_use_louie_branding(path: Path):
    text = path.read_text(encoding="utf-8")
    matches = sorted({match.group(0) for match in FORBIDDEN_BRANDING.finditer(text)})
    assert not matches, (
        f"{path.relative_to(REPO)} uses non-standard product branding {matches}; "
        'use "Louie.ai" on first mention and "Louie" thereafter.'
    )

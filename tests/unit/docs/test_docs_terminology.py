"""Keep deprecated notebook terminology out of public documentation."""

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]

# These are literal REST routes retained in the architecture reference.
ALLOWED_REST_WIRE_PATHS = (
    "/api/dthread/{thread_id}/cell",
    "/api/dthread/{thread_id}/df/block/{block_id}/arrow",
    "/api/dthread/create",
)
DEPRECATED_TERMS = re.compile(r"datathreads?|dthreads?", re.IGNORECASE)


def _docs_sources():
    yield from sorted((REPO / "docs").rglob("*.md"))
    yield from sorted((REPO / "docs").rglob("*.ipynb"))
    yield REPO / "README.md"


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

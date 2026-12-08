"""Public wire types for the Incident Timelines REST API."""

from __future__ import annotations

from typing import Literal, TypedDict

TimelineShareMode = Literal["Public", "Private", "Organization"]
TimelineEffort = Literal["none", "low", "medium", "high"]
TimelineStatus = Literal["generating", "ready", "failed", "cancelled"]
TimelineSeverity = Literal["critical", "high", "medium", "low", "informational"]
TimelineOutcome = Literal["succeeded", "failed", "denied", "attempted", "unknown"]
TimelineConfidence = Literal["low", "medium", "high"]
TimelineNegativeType = Literal[
    "dead_end", "benign", "off_incident", "correction", "open_lead", "scope_bound"
]


class TimelineEvidence(TypedDict, total=False):
    """Provenance pointer in a gold-shape event or finding."""

    source: str | None
    """Origin system or log table (for example ``"splunk"`` or ``"cloudtrail"``)."""
    locator: str | None
    """Record identifier, cell ID, or URL pointing to the backing evidence."""
    query: str | None
    """Query used to retrieve the supporting evidence."""


class _TimelineGoldBeatRequired(TypedDict):
    """Required core fields for one event in a timeline's ordered story."""

    step: int
    """1-based sequence index in the incident spine."""
    time: str | None
    """ISO-8601 timestamp when the event occurred, if known."""
    host: str | None
    """Primary host or asset where the event occurred."""
    event: str
    """Concise description of what happened in this step."""
    actor: str | None
    """Account, principal, or process responsible for the action."""
    outcome: TimelineOutcome
    """Observed result of the action (``succeeded``, ``failed``, ``denied``, etc.)."""
    confidence: TimelineConfidence
    """Analyst or model confidence in this event (``low``, ``medium``, ``high``)."""


class TimelineGoldBeat(_TimelineGoldBeatRequired, total=False):
    """One ordered event (beat) in a timeline's incident spine."""

    assessment: str
    """Analyst/LLM interpretation of why this event matters."""
    movement: str
    """Lateral movement or MITRE-style progression note (for example ``"A -> B"``)."""
    evidence: list[TimelineEvidence]
    """Supporting provenance pointers for this event."""


class _TimelineGoldLeafRequired(TypedDict):
    """Required fields for one pinned value or indicator in the gold-shape body."""

    id: str
    label: str
    value: str


class TimelineGoldLeaf(_TimelineGoldLeafRequired, total=False):
    """One pinned indicator or artifact (leaf) attached to the incident timeline."""

    note: str
    """Optional analyst caveat or context for this pinned indicator."""


class TimelineNegativeFinding(TypedDict):
    """A checked item kept outside the event sequence."""

    item: str
    type: TimelineNegativeType


class TimelineGoldEntity(TypedDict):
    """An asset or actor summarized in the incident environment."""

    id: str
    type: str
    role: str | None
    assessment: str | None
    high_value: bool
    reached: Literal["reached", "not_reached", "unknown"]


class TimelineEnvironment(TypedDict, total=False):
    """Environment summary in the gold-shape body."""

    entities: list[TimelineGoldEntity]
    high_value: list[str]
    blast_radius: str


class TimelineGoldShape(TypedDict, total=False):
    """Four-part structured incident document accepted by ``create()``."""

    title: str
    """Short human-readable incident title."""
    entrypoint: str
    """Initial alert, question, or trigger that started the investigation."""
    spine: list[TimelineGoldBeat]
    """Ordered sequence of key incident events (beats)."""
    leaves: list[TimelineGoldLeaf]
    """Pinned indicators, IOCs, or key values referenced by the incident."""
    negative_space: list[TimelineNegativeFinding]
    """Checked hypotheses, dead ends, or benign items explicitly ruled out."""
    environment: TimelineEnvironment
    """Summary of affected entities, high-value assets, and blast radius."""


class _TimelineCreateRequired(TypedDict):
    """Required fields for creating a timeline from an existing gold-shape document."""

    gold_shape: TimelineGoldShape


class TimelineCreateRequest(_TimelineCreateRequired, total=False):
    """JSON body for ``POST /api/timeline`` (symbolic, non-LLM creation)."""

    name: str | None
    source_dthread_id: str | None
    """Source notebook ID to link this timeline to (wire key ``source_dthread_id``)."""
    share_mode: TimelineShareMode
    folder: str


class _TimelineGenerateRequired(TypedDict):
    """Required fields for starting a timeline generation job."""

    prompt: str


class TimelineGenerateRequest(_TimelineGenerateRequired, total=False):
    """JSON body for ``POST /api/timeline/generate`` (async LLM generation)."""

    source_dthread_id: str | None
    """Source notebook ID to analyze (wire key ``source_dthread_id``)."""
    share_mode: TimelineShareMode
    effort: TimelineEffort | None


class TimelineManifest(TypedDict):
    """Timeline summary returned by ``list()``, ``generate()``, and search results."""

    id: str
    name: str
    entrypoint: str
    author: int
    author_name: str
    org: int
    org_name: str
    share_mode: TimelineShareMode
    folder: str
    status: TimelineStatus
    error: str | None
    progress: str | None
    source_dthread_id: str | None
    """Linked source notebook ID, if any (wire key ``source_dthread_id``)."""
    source_run_id: str | None
    generation: int
    state_version: int
    severity: TimelineSeverity | None
    n_beats: int
    """Number of ordered events (beats) in the timeline spine."""
    n_iocs: int
    """Number of pinned indicators/IOCs in the timeline."""
    n_hosts: int
    """Number of distinct hosts involved in the incident."""
    blast_radius: int
    """Estimated count of impacted assets."""
    crown_jewel: str | None
    """Highest-value asset reached or targeted, if identified."""
    window_start: str | None
    """ISO-8601 timestamp of the earliest observed event."""
    window_end: str | None
    """ISO-8601 timestamp of the latest observed event."""
    created_at: str
    updated_at: str


class Timeline(TimelineManifest):
    """Full timeline response, including its gold-shape incident body."""

    gold_shape: TimelineGoldShape


class TimelineSearchHit(TypedDict):
    """One search or related result, with its match evidence and score."""

    timeline: TimelineManifest
    shared: list[str]
    score: float

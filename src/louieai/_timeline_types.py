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
    locator: str | None
    query: str | None


class _TimelineGoldBeatRequired(TypedDict):
    """One event in a timeline's ordered story."""

    step: int
    time: str | None
    host: str | None
    event: str
    actor: str | None
    outcome: TimelineOutcome
    confidence: TimelineConfidence


class TimelineGoldBeat(_TimelineGoldBeatRequired, total=False):
    """Optional explanatory details for one incident event."""

    assessment: str
    movement: str
    evidence: list[TimelineEvidence]


class _TimelineGoldLeafRequired(TypedDict):
    """One pinned value or indicator in the gold-shape body."""

    id: str
    label: str
    value: str


class TimelineGoldLeaf(_TimelineGoldLeafRequired, total=False):
    """Optional caveat for one pinned value."""

    note: str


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
    """Extensible four-part incident document accepted by create()."""

    title: str
    entrypoint: str
    spine: list[TimelineGoldBeat]
    leaves: list[TimelineGoldLeaf]
    negative_space: list[TimelineNegativeFinding]
    environment: TimelineEnvironment


class _TimelineCreateRequired(TypedDict):
    """JSON body for creating a timeline from an existing gold-shape document."""

    gold_shape: TimelineGoldShape


class TimelineCreateRequest(_TimelineCreateRequired, total=False):
    """Optional metadata accepted alongside a required gold-shape body."""

    name: str | None
    source_dthread_id: str | None
    share_mode: TimelineShareMode
    folder: str


class _TimelineGenerateRequired(TypedDict):
    """JSON body for starting a timeline generation job."""

    prompt: str


class TimelineGenerateRequest(_TimelineGenerateRequired, total=False):
    """Optional settings for the generation request."""

    source_dthread_id: str | None
    share_mode: TimelineShareMode
    effort: TimelineEffort | None


class TimelineManifest(TypedDict):
    """Timeline fields returned by list(), generate(), and search results."""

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
    source_run_id: str | None
    generation: int
    state_version: int
    severity: TimelineSeverity | None
    n_beats: int
    n_iocs: int
    n_hosts: int
    blast_radius: int
    crown_jewel: str | None
    window_start: str | None
    window_end: str | None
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

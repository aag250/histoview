"""Data models.

Two layers:
  * Input models (``*In``) validate the hand-curated YAML in ``data/``.
  * Export models are the contract with the viewer (A2). Their JSON Schema is
    written to ``schema/`` and turned into TypeScript types for the viewer, so
    there is one source of truth for data shapes.
"""

from __future__ import annotations

import datetime as _dt
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from . import dates

CONTRACT_VERSION = "0.3.0"


# --- enums (shared) ----------------------------------------------------------


class Relation(StrEnum):
    direct = "direct"
    vassal = "vassal"
    protectorate = "protectorate"
    personal_union = "personal_union"
    occupied = "occupied"
    contested = "contested"
    claimed = "claimed"
    nominal = "nominal"


class TransitionType(StrEnum):
    union = "union"
    annexation = "annexation"
    split = "split"
    secession = "secession"
    partition = "partition"
    cession = "cession"
    succession = "succession"  # succession / rename
    conquest = "conquest"
    restoration = "restoration"


class Side(StrEnum):
    in_ = "in"
    out = "out"


class Role(StrEnum):
    ends = "ends"
    continues = "continues"
    new = "new"
    gains = "gains"
    cedes = "cedes"


class ContinuityType(StrEnum):
    successor = "successor"
    restoration = "restoration"
    claimed_successor = "claimed_successor"


class RecordLink(StrEnum):
    part_of = "part_of"
    caused_by = "caused_by"
    related_to = "related_to"


class Origin(StrEnum):
    manual = "manual"
    derived = "derived"


# --- input models ------------------------------------------------------------


def _date_text(v: object) -> object:
    # PyYAML turns 1410-07-15 into datetime.date and 1569 into int.
    if isinstance(v, _dt.date):
        return v.isoformat()
    if isinstance(v, int):
        return str(v)
    return v


DateText = Annotated[str, BeforeValidator(_date_text)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class CategoryIn(_In):
    id: str
    label: str
    color: str


class RegionIn(_In):
    id: str
    name: str
    parent: str | None = None
    iso_a3: str | None = None  # Natural Earth ADM0_A3 for the geometry spike
    note: str | None = None


class TimedName(_In):
    name: str
    start: DateText | None = None
    end: DateText | None = None


class Membership(_In):
    """A polity that is a constituent part of a composite polity (e.g. the
    Crown of Poland within the Commonwealth). Not in requirements v0.2; added
    by the POC, see docs/poc-findings.md."""

    parent: str
    start: DateText | None = None
    end: DateText | None = None


class PolityIn(_In):
    id: str
    name: str
    names: list[TimedName] = []
    start: DateText
    end: DateText | None = None
    government: str | None = None
    capitals: list[TimedName] = []
    member_of: list[Membership] = []
    color: str | None = None
    importance: int | None = Field(None, ge=0, le=100)
    sources: list[str] = []
    cliopatria: list[str] = []  # Cliopatria polity names that match (geometry spike)
    qid: str | None = None  # Wikidata item, where known without a Wikipedia lookup


class ControlIn(_In):
    polity: str
    region: str
    relation: Relation
    start: DateText
    end: DateText
    overlord: str | None = None
    share: float | None = Field(None, gt=0, le=1)
    sources: list[str] = []
    note: str | None = None


class ParticipantIn(_In):
    polity: str
    side: Side
    role: Role
    regions: list[str] = []


class FlowIn(_In):
    """Explicit territory flow between two participants of a transition.
    Optional: when a transition has none, flows are inferred (lineage.py)."""

    source: str = Field(alias="from")
    target: str = Field(alias="to")
    regions: list[str] = []
    share: float | None = Field(None, gt=0, le=1)


class TransitionIn(_In):
    id: str
    type: TransitionType
    date: DateText
    title: str
    participants: list[ParticipantIn]
    flows: list[FlowIn] = []
    record: str | None = None
    importance: int | None = Field(None, ge=0, le=100)
    sources: list[str] = []


class ContinuityIn(_In):
    source: str = Field(alias="from")
    target: str = Field(alias="to")
    type: ContinuityType
    sources: list[str] = []


class RecordIn(_In):
    id: str
    title: str
    date: DateText | None = None
    start: DateText | None = None
    end: DateText | None = None
    regions: list[str]
    categories: list[str] = Field(min_length=1)
    importance: int | None = Field(None, ge=0, le=100)
    sources: list[str] = []
    description: str | None = None
    location: tuple[float, float] | None = None  # (lat, lon)
    part_of: str | None = None
    caused_by: list[str] = []
    related: list[str] = []
    # imported records (data/imported/): not yet reviewed by a curator
    status: Literal["curated", "imported"] = "curated"
    qid: str | None = None
    placed: Literal["located", "participant"] | None = None

    @model_validator(mode="after")
    def _event_or_span(self) -> RecordIn:
        if self.date and (self.start or self.end):
            raise ValueError("use either date (event) or start/end (span), not both")
        if not self.date and not (self.start and self.end):
            raise ValueError("a record needs date, or both start and end")
        return self


class SourceIn(_In):
    id: str
    title: str
    url: str | None = None
    license: str | None = None
    note: str | None = None


# --- export models (contract) ------------------------------------------------


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FuzzyDate(_Out):
    earliest: int = Field(description="Julian Day Number, inclusive")
    latest: int = Field(description="Julian Day Number, inclusive")
    precision: dates.Precision
    text: str

    @classmethod
    def of(cls, text: str) -> FuzzyDate:
        d = dates.parse(text)
        return cls(earliest=d.earliest, latest=d.latest, precision=d.precision, text=d.text)


class Importance(_Out):
    computed: int | None = None
    override: int | None = None
    effective: int


class Category(_Out):
    id: str
    label: str
    color: str


class Region(_Out):
    id: str
    name: str
    parent: str | None
    children: list[str]
    depth: int


class Source(_Out):
    id: str
    title: str
    url: str | None = None
    license: str | None = None
    wikidata: str | None = None


class TimedValue(_Out):
    value: str
    start: FuzzyDate | None = None
    end: FuzzyDate | None = None


class PolityMembership(_Out):
    parent: str
    start: FuzzyDate | None = None
    end: FuzzyDate | None = None


class Polity(_Out):
    id: str
    name: str
    names: list[TimedValue]
    start: FuzzyDate
    end: FuzzyDate | None
    government: str | None = None
    capitals: list[TimedValue]
    member_of: list[PolityMembership]
    color: str
    importance: Importance
    sources: list[str]
    origin: Origin = Origin.manual


class Control(_Out):
    id: str
    polity: str
    region: str
    relation: Relation
    start: FuzzyDate
    end: FuzzyDate
    overlord: str | None = None
    share: float | None = None
    origin: Origin
    sources: list[str]
    note: str | None = None


class Participant(_Out):
    polity: str
    side: Side
    role: Role
    regions: list[str]


class Flow(_Out):
    """Territory or identity passing from one polity to another at a
    transition; the edges of the lineage view (FR-V19)."""

    source: str
    target: str
    regions: list[str]
    share: float | None = None
    partial: bool = Field(description="True if the source continues after the transition")
    inferred: bool = Field(description="Inferred from roles and regions, not curated")


class Transition(_Out):
    id: str
    type: TransitionType
    date: FuzzyDate
    title: str
    participants: list[Participant]
    flows: list[Flow]
    regions: list[str] = Field(description="Regions where the transition is drawn")
    record: str | None = None
    importance: Importance
    sources: list[str]


class Continuity(_Out):
    source: str
    target: str
    type: ContinuityType
    sources: list[str]


class RecordRelation(_Out):
    type: RecordLink
    target: str


class HistoryRecord(_Out):
    id: str
    kind: Literal["event", "span"]
    title: str
    description: str | None = None
    summary: str | None = Field(None, description="Lead text fetched from Wikipedia")
    start: FuzzyDate
    end: FuzzyDate
    regions: list[str]
    categories: list[str]
    primary_category: str
    importance: Importance
    sources: list[str]
    location: tuple[float, float] | None = None
    relations: list[RecordRelation]
    status: Literal["curated", "imported"] = Field(
        "curated", description="imported = from Wikidata, not yet reviewed")
    qid: str | None = None


class TileRef(_Out):
    """One record tile: the records of one importance band whose dates overlap
    one time bucket (T1-T3)."""

    key: str
    path: str = Field(description="Relative to the index file")
    min_importance: int = Field(description="Inclusive lower bound of the band")
    max_importance: int = Field(description="Exclusive upper bound of the band")
    start: int = Field(description="Bucket start, JDN")
    end: int = Field(description="Bucket end, JDN (exclusive)")
    count: int


class Tile(_Out):
    """Contents of a record tile."""

    contract: str = CONTRACT_VERSION
    records: list[HistoryRecord]
    sources: list[Source]


class SearchEntry(_Out):
    """Compact entry of the search index (T4): every record, loaded or not."""

    id: str
    title: str
    start: int
    importance: int
    imported: bool
    tile: str


class Dataset(_Out):
    """The index file (T4): everything except records, which come in tiles
    listed in `tiles`. A single-file build may still carry `records`."""

    contract: str = CONTRACT_VERSION
    generated: str
    time_range: tuple[int, int] = Field(description="Default view, JDN")
    categories: list[Category]
    regions: list[Region]
    polities: list[Polity]
    sources: list[Source]
    records: list[HistoryRecord]
    control: list[Control]
    transitions: list[Transition]
    continuity: list[Continuity]
    tiles: list[TileRef] = []

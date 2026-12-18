"""Load and schema-check the hand-curated YAML in data/ (FR-P1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel, ValidationError

from .models import (
    CategoryIn,
    ContinuityIn,
    ControlIn,
    PolityIn,
    RecordIn,
    RegionIn,
    SourceIn,
    TransitionIn,
)

T = TypeVar("T", bound=BaseModel)


@dataclass
class Bundle:
    categories: list[CategoryIn] = field(default_factory=list)
    regions: list[RegionIn] = field(default_factory=list)
    sources: list[SourceIn] = field(default_factory=list)
    polities: list[PolityIn] = field(default_factory=list)
    control: list[ControlIn] = field(default_factory=list)
    transitions: list[TransitionIn] = field(default_factory=list)
    continuity: list[ContinuityIn] = field(default_factory=list)
    records: list[RecordIn] = field(default_factory=list)
    # computed data (FR-P10): polities and control rows derived from geometry
    derived_polities: list[PolityIn] = field(default_factory=list)
    derived_control: list[ControlIn] = field(default_factory=list)
    # where each item came from, for error messages: id(obj) -> "file#index"
    origin: dict[int, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _load_list[T: BaseModel](path: Path, model: type[T], bundle: Bundle) -> list[T]:
    if not path.exists():
        return []
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except yaml.YAMLError as e:
        bundle.errors.append(f"{path.name}: YAML error: {e}")
        return []
    if not isinstance(raw, list):
        bundle.errors.append(f"{path.name}: expected a list at top level")
        return []
    out: list[T] = []
    for i, item in enumerate(raw):
        where = f"{path.name}#{i}"
        if isinstance(item, dict) and "id" in item:
            where += f" ({item['id']})"
        try:
            obj = model.model_validate(item)
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(p) for p in err["loc"])
                bundle.errors.append(f"{where}: {loc}: {err['msg']}")
            continue
        bundle.origin[id(obj)] = where
        out.append(obj)
    return out


def load(data_dir: Path) -> Bundle:
    b = Bundle()
    b.categories = _load_list(data_dir / "categories.yaml", CategoryIn, b)
    b.regions = _load_list(data_dir / "regions.yaml", RegionIn, b)
    b.sources = _load_list(data_dir / "sources.yaml", SourceIn, b)
    b.polities = _load_list(data_dir / "polities.yaml", PolityIn, b)
    b.control = _load_list(data_dir / "control.yaml", ControlIn, b)
    b.transitions = _load_list(data_dir / "transitions.yaml", TransitionIn, b)
    b.continuity = _load_list(data_dir / "continuity.yaml", ContinuityIn, b)
    for path in sorted((data_dir / "records").glob("*.yaml")):
        b.records.extend(_load_list(path, RecordIn, b))
    # candidate records imported from Wikidata, pending review
    for path in sorted((data_dir / "imported").glob("*.yaml")):
        b.records.extend(_load_list(path, RecordIn, b))
    for path in sorted((data_dir / "derived").glob("*.yaml")):
        _load_derived(path, b)
    return b


def _load_derived(path: Path, b: Bundle) -> None:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        b.errors.append(f"{path.name}: YAML error: {e}")
        return
    for key, model, target in (
        ("polities", PolityIn, b.derived_polities),
        ("control", ControlIn, b.derived_control),
    ):
        for i, item in enumerate(raw.get(key, [])):
            where = f"derived/{path.name}:{key}#{i}"
            try:
                obj = model.model_validate(item)
            except ValidationError as e:
                b.errors.extend(f"{where}: {err['loc']}: {err['msg']}" for err in e.errors())
                continue
            b.origin[id(obj)] = where
            target.append(obj)

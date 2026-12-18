"""Flows between polities at transitions: the edges of the lineage view (FR-V19).

Curated ``flows`` on a transition are used as given. Otherwise they are
inferred from participant roles and regions:

  sources = participants that end or cede; if there are none, participants
            on the "out" side that continue (e.g. England into the
            Interregnum in 1649)
  targets = participants that are new or gain; if there are none,
            participants on the "in" side that continue (e.g. Spain absorbing
            Castile and Aragon in 1716)

Each source is linked to the targets that share a region with it. A source
or target with no regions listed is linked to everything on the other side.
Transitions with no sources or no targets (personal unions where both
parties simply continue) have no flows.
"""

from __future__ import annotations

from .models import Flow, ParticipantIn, Role, Side, TransitionIn


def _sources(ps: list[ParticipantIn]) -> list[ParticipantIn]:
    out = [p for p in ps if p.role in (Role.ends, Role.cedes)]
    return out or [p for p in ps if p.role == Role.continues and p.side == Side.out]


def _targets(ps: list[ParticipantIn]) -> list[ParticipantIn]:
    out = [p for p in ps if p.role in (Role.new, Role.gains)]
    return out or [p for p in ps if p.role == Role.continues and p.side == Side.in_]


def flows_for(t: TransitionIn) -> list[Flow]:
    roles = {p.polity: p.role for p in t.participants}

    def partial(pid: str) -> bool:
        return roles.get(pid) != Role.ends

    if t.flows:
        return [
            Flow(source=f.source, target=f.target, regions=f.regions, share=f.share,
                 partial=partial(f.source), inferred=False)
            for f in t.flows
        ]
    srcs, tgts = _sources(t.participants), _targets(t.participants)
    out: list[Flow] = []
    for s in srcs:
        for g in tgts:
            if s.polity == g.polity:
                continue
            common = sorted(set(s.regions) & set(g.regions))
            if common or not s.regions or not g.regions:
                out.append(Flow(source=s.polity, target=g.polity, regions=common,
                                partial=partial(s.polity), inferred=True))
    # a source whose regions matched no target still goes somewhere
    linked = {f.source for f in out}
    for s in srcs:
        if s.polity not in linked:
            out.extend(
                Flow(source=s.polity, target=g.polity, regions=[],
                     partial=partial(s.polity), inferred=True)
                for g in tgts if g.polity != s.polity
            )
    return out

"""Which feature switches a game runs with: ruleset defaults, then a scenario's pins, then command-line flags."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from armada.rulesets.loader import list_features
from armada.scenarios.scenario import Scenario


def resolve_switches(ref: str | Path, scenario: Scenario | None = None, with_: Iterable[str] = (),
                     without: Iterable[str] = ()) -> dict[str, bool]:
    """The on/off map for every feature ``ref`` declares: defaults, then ``scenario`` pins, then the flags.

    A flag that contradicts a scenario pin, a name in both ``with_`` and ``without``, and a name that is not a
    declared feature (in a pin or a flag) raise ValueError.
    """
    features = list_features(ref)
    out = {f.name: f.default for f in features}
    pins = dict(scenario.features) if scenario is not None else {}
    on, off = set(with_), set(without)
    for name in sorted(set(pins) | on | off):
        if name not in out:
            raise ValueError(f"unknown feature {name!r}; {ref} declares {sorted(out)}")
    if both := sorted(on & off):
        raise ValueError(f"feature {both[0]!r} is both switched on and off")
    out.update(pins)
    for names, value in ((on, True), (off, False)):
        for name in sorted(names):
            if name in pins and pins[name] != value:
                raise ValueError(f"feature {name!r} is pinned {'on' if pins[name] else 'off'} by the scenario "
                                 f"and cannot be switched {'on' if value else 'off'}")
            out[name] = value
    return out

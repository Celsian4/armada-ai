# Geometry module design

Date: 2026-12-01 · Status: approved by Carter 2026-12-01, with the change that table size is adjustable

## Intent

Carter wants a computer opponent for Star Wars: Armada. The computer has to judge the table the way a careful human would: what is in arc, at what range, whether line of sight is blocked, and where a ship ends up after a maneuver. Every later layer (rules engine, bots, search, self-play) sits on top of these answers, so they must be correct, and they must be fast enough for self-play to run thousands of games.

This document covers only the geometry module (`armada/geometry/`) and the data files it reads. The rules engine, bots and UI are separate designs.

Rules baseline: AMG Rules Reference 1.6.0 (effective 10 Jan 2025) plus Errata 5.5. Page references below are to that document.

## Goals

- Answer every geometric question the rules ask, for ships and squadrons on a table of any size (3 ft × 6 ft by default), in continuous millimetre coordinates.
- No numbers in the code. Every length, angle and per-ship shape comes from data files, which today hold placeholder values marked unconfirmed (Carter's rule).
- Fast: hot queries in plain Python, plus a batched NumPy path for "all options at once" (see Performance).
- Trusted: every query is checked against Shapely on thousands of random cases in the tests.

## Non-goals

- No game rules here. Geometry says "this hull zone is at medium range with line of sight, obstructed by ship X". The engine decides what that means (remove a die, and so on). Damage from overlaps, obstacle effects, engagement consequences and squadron placement choices belong to the engine.
- No huge ships, auxiliary arcs or special obstacles (dust fields, purrgil, gravity rifts) in this first version. The design leaves room for them.
- No 3D, no grid, no drawing (a separate plot helper lives in `runners/`).

## Anti-goals

- A measurement hard-coded anywhere outside the data files.
- Geometry that silently disagrees with the physical tools once Carter's real measurements are entered. Tests assert behaviour relative to the configured values, never literal numbers, so swapping in real measurements must not break tests that are still true.
- A design that needs a rewrite to go fast later.

## Approaches considered

1. **Own code with NumPy.** About 300 lines, no runtime dependency, easy to speed up later. Risk: edge-case bugs.
2. **Shapely in the game code.** Less code, robust. Each call is slow, it can't be batched or compiled, and dropping it later means a rewrite.
3. **Own code in the game, Shapely only in the tests.** *Chosen by Carter (2026-12-01)*, on condition the geometry is fast. Our code runs the game; property-based tests compare every answer with Shapely on random shapes.

## Data files (all numbers live here)

All files are TOML, under `armada/data/`. Each value carries a `confirmed = false` flag (or the file has a `[meta] confirmed = false` section) so the code can warn when placeholders are in use.

### `measurements.toml`

| Key | Meaning | Placeholder source |
| --- | --- | --- |
| `play_area.presets` | Named table sizes, each a width and depth in mm, with the setup-area margins for that size: `standard` 3 ft × 6 ft with a 3 ft × 4 ft setup area (p.16), `core` 3 ft × 3 ft where the whole table is the setup area (p.16). More presets can be added, and a game can also pass any custom width and depth | Rules Reference p.16 |
| `play_area.default` | Preset used when a game doesn't choose one (`standard`) | — |
| `range_ruler.close_mm`, `medium_mm`, `long_mm` | End of each range band, from the zero end. `long_mm` is the ruler length, 1 ft | Ruler length from p.15; band ends are community placeholders |
| `distance.band_end_mm` (5 values) | End of distance 1 to 5 | Community placeholders |
| `bases.small`, `bases.medium`, `bases.large` (width, length) | Ship base rectangles, used for overlap, obstruction and play-area checks. Shield dials sit inside this rectangle (my call; the rules count them as part of the base) | Community placeholders |
| `bases.<size>.token_inset_mm` | Gap between the base edge and the printed ship token. Hull zones are the token, not the base (p.8), so range and arc use the token rectangle | Placeholder |
| `squadron_base.diameter_mm` | Round squadron base | Community placeholder |
| `maneuver_tool.*` | See "Maneuver tool model" | Placeholders |

Range and distance follow the rule that a line belongs to the band nearer the zero end (p.15): a distance exactly equal to a band end is in that band.

### `ship_geometry/<ship-id>.toml`

One file per ship type (three for now: Victory II Star Destroyer, CR90 Corvette, Nebulon-B Frigate). Ship cards say only "small/medium/large"; the printed token carries the rest.

- `base_size`: small, medium or large (must match the card data).
- Four arc lines, each given as two points in the ship's own frame: where the line meets the edge of the ship token, and the inner point where it meets its partner line. Coordinates are fractions of the token's width and length (so they scale if a measurement changes). Hull-zone polygons are the token rectangle cut along these lines.
- One yellow targeting point per hull zone, also as fractions.
- `confirmed = false` until Carter photographs or measures each token.

Placeholder arc lines: front and rear arcs meet at points on the centre line at a fixed fraction from each end (same fraction for every ship until measured).

### `obstacles.toml`

Each obstacle is an outline made of one or more convex polygons (an irregular asteroid field is split into convex pieces), or a circle (the station). Overlap and line-of-sight tests run on every piece. Placeholder outlines until Carter measures the real tokens. *My call*: this keeps every algorithm convex-only while still matching irregular shapes.

## Coordinate system

- Origin at one corner of the play area; x along the long edge, y along the short edge, millimetres, float64.
- The table is a `PlayArea` value (width, depth, setup area) chosen per game, from a preset or custom sizes, and passed to every query that needs it. Nothing assumes a particular size.
- A `Pose` is `(x, y, heading)`, heading in radians, measured from +x anticlockwise. A ship's pose is the centre of its base; heading points out of its front edge.
- Each ship type has its shapes stored once in its own frame (base rectangle, hull-zone polygons, arc rays, targeting points, maneuver guide positions). Placing a ship transforms those local shapes by its pose. Transformed shapes are cached per (ship, pose) so repeated queries in one game state don't redo the work.

## Public interface

Pure functions over small immutable value types. No game state, no globals: the loaded measurements object is passed in or bound into a `Geometry` context created once at start.

Value types: `Pose`, `Polygon` (tuple of points, counter-clockwise, convex), `ShipShape` (local base, hull zones, arc rays, targeting points), `PlacedShip` (shape + pose, cached world polygons), `PlacedSquadron` (centre + radius), `Obstacle` (convex polygon, kind).

Queries:

| Function | Answer | Rule |
| --- | --- | --- |
| `in_arc(attacker, zone, target_part)` | Whether any part of the target hull zone or squadron base is inside the attacking zone's arc, lines included | p.6, p.11 |
| `attack_range(attacker, zone, target_part)` | Range band (close, medium, long, or beyond) and the exact mm, measured from the closest point of the attacking hull zone to the closest point of the target part *that lies inside the arc* | p.11, p.15 |
| `distance_band(a, b)` | Distance 1–5 or beyond between any two components, closest points | p.15 |
| `line_of_sight(attacker, zone, target_part, others, obstacles)` | One of: clear, obstructed (with what), or blocked (traced through the defender's own non-defending hull zone). Traced between targeting points (hull zones) or base centres (squadrons). Squadrons and the attacker's own zones never obstruct | p.10, p.13 |
| `maneuver_poses(ship, speed, clicks, side)` | The ship's final pose, and the tool's footprint for that course | p.17–18 |
| `all_maneuver_end_poses(ship, speed, yaw_chart)` | Batched NumPy: every legal click combination for a speed, as arrays | — |
| `ship_overlaps(placed, others)` / `squadron_overlaps(...)` / `obstacle_overlaps(...)` | Which components a base overlaps (shield dials count as part of the base; touching is not overlapping) | p.14 |
| `squadron_move_reach(squadron, speed)` / `squadron_can_reach(squadron, speed, point)` | The reachable set of new base centres (a disc around the start whose radius comes from the distance band for its speed and the base size, since the ruler starts at the base edge and the base may not cross the band line), and a test for one point. Overlap and play-area filtering is left to the engine, which already has the overlap queries | p.20–21 |
| `inside_play_area(component, play_area)` | Whether the whole base is on the table given that game's `PlayArea` | p.14 |
| `in_setup_area(component, play_area)` / `in_deployment_zone(component, play_area, player)` | Setup and deployment checks for the chosen table | p.5, p.16 |

The engine uses these to run the rules, for example the overlap retreat: try the speed, if the final base overlaps a ship then try speed − 1, and so on down to 0.

## Maneuver tool model

From the Rules Reference (p.17–18), for normal ships:

1. Straighten the tool, then click each joint up to the yaw value on the speed chart, left or right independently ("–" = straight, "I" = 1 click, "II" = 2 clicks).
2. Insert the guides of the first segment into the notches on one side of the front of the base. Slide the ship off, then slide its front notches over the guides at the joint that matches the speed.
3. The ship must finish on the same side of the tool it started on. If the tool would overlap the ship's final position, use the other side. If both sides work, the owner chooses.
4. Speed 0 leaves the ship in place. A speed-0 yaw (from an effect) uses the last joint only.

Model:

- The tool is a chain: a start piece, then one segment per speed step, separated by joints. Each segment has a length and a width; each joint has a click angle. All of these come from `measurements.toml` (`segment_length_mm`, `segment_width_mm`, `start_length_mm`, `click_deg`, list of per-joint values so unequal segments are possible).
- Walking the chain gives a "guide frame" (position and direction) at each joint. Yaw at a joint turns every segment after it.
- The ship's pose relative to the guides it starts on is a fixed transform, determined by the base size and the side used (from the notch position in `measurements.toml`). The final pose is that same transform applied to the guide frame at the speed's joint. Because the transform is the same at start and finish, the ship stays on the same side of the tool, as the rules require.
- **Open, for Carter to check on the real tool:** whether the ship's final heading follows the segment before or after the final joint. The model has a single setting for this (`final_heading = "after_joint"` placeholder), so it is a data change, not a code change, once Carter checks.
- The tool's footprint (rectangles for each segment up to the final joint) is returned so the engine can apply the side rule and the plot can draw it.

## Line of sight and obstruction detail

- Trace a segment from the attacker's point (targeting point or base centre) to the defender's point. Squadrons use the centre of the base (p.10).
- If the segment passes through any hull zone of the defending ship other than the defending zone: no line of sight.
- For each other ship base (not attacker, not defender) and each obstacle: if the segment intersects it, the attack is obstructed. Squadrons never obstruct. Return the list of obstructing components so the engine and the UI can explain the result.
- Touching counts as intersecting for obstruction; the shared boundary rule follows Shapely's `intersects`, which the tests use as the oracle.

## Performance

Targets on one CPU core, measured by benchmark tests that fail the build if they regress more than 50%:

| Query | Target |
| --- | --- |
| `in_arc` + `attack_range` for one hull zone pair | ≤ 30 µs |
| `line_of_sight` with 10 other ships and 6 obstacles | ≤ 50 µs |
| One maneuver final pose | ≤ 20 µs |
| All end poses for one speed (up to 3 joints with ±2 clicks: 125 courses) | ≤ 2 ms, batched |
| Every attack option for one ship against 6 enemy ships (4 × 6 zone pairs, arcs, range, LOS) | ≤ 2 ms |

How:

- Single queries use plain Python floats on tuples. For shapes with 4–8 corners this beats NumPy, whose per-call overhead is about a microsecond per operation.
- Batch queries use NumPy arrays (for example all maneuver courses at once).
- Shapes in a ship's own frame are computed once at load; world shapes are cached per pose.
- The algorithms are written so the scalar core can be compiled with Numba, or moved to Rust, without changing the interface. *My call*: if a target is missed in plain Python, first add a cheap bounding-circle pre-check, then Numba. Both are allowed in this first version.
- Benchmarks compare against the fixed targets above. They are enforced when run locally and reported, not enforced, in CI, because shared CI machines vary too much.

## Testing

- Unit tests for each query with hand-built cases that follow the rules text (a target exactly on an arc line is in arc; a distance exactly on a band end is in the nearer band; a ship passing through another during a move is fine, only the end matters).
- Property tests with Hypothesis: thousands of random poses and shapes, each answer compared with the same computation in Shapely (distance, intersection, containment, clipping). Agreement within 1e-6 mm.
- Invariants: moving at speed 0 leaves the pose unchanged; a straight course moves the ship straight ahead by the configured total length; mirroring all clicks mirrors the end pose; range never depends on which hull zone of the defender is outside the arc.
- Tests read their numbers from the loaded measurements, never from literals, so real measurements can replace placeholders without editing tests.
- Benchmarks with `pytest-benchmark`.

## Module layout

```
armada/
  data/
    measurements.toml
    ship_geometry/victory-ii-class-star-destroyer.toml, cr90-corvette-a.toml, nebulon-b-escort-frigate.toml
    config.py            # loads TOML into frozen dataclasses, warns on unconfirmed values
  geometry/
    primitives.py        # Pose, transforms, segment/polygon distance, intersection, clipping (scalar)
    batch.py             # NumPy batched versions
    shapes.py            # ShipShape, PlacedShip, PlacedSquadron, Obstacle, caching
    arcs.py              # in_arc, clipping a target to an arc
    ranges.py            # attack_range, distance_band
    sight.py             # line_of_sight, obstruction
    maneuver.py          # tool chain, final poses, footprint
    overlap.py           # overlaps, play-area checks
tests/geometry/          # one test file per module, Shapely oracle, benchmarks
```

Python 3.12 or newer. Runtime dependency: NumPy. Test dependencies: pytest, Hypothesis, Shapely, pytest-benchmark.

## Left to the builder

- Exact internal algorithms (separating axis test, Sutherland–Hodgman clipping, segment distance) and file splits within the layout above.
- Placeholder values, as long as each is marked unconfirmed and documented with where it came from.
- Tolerance handling for floating-point ties, as long as it is one configured epsilon.

## Open questions for Carter (do not block building)

1. Physical measurements (ruler bands, distance bands, bases, tool segments, click angle, notch positions).
2. Arc lines and targeting points for the three starter ships (a photo of each token next to a ruler is enough).
3. On the real tool: does the ship's final heading follow the segment before or after the final joint?
4. Later, a few measured real moves (start and end position of a ship on the table, for two or three speeds and clicks) to use as ground-truth tests for the tool model. Shapely checks the maths, but only the real table can check the model.

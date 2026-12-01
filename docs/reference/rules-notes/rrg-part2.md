# RRG 1.6.0, part 2 (offset 39,000 to ~80,000): engine-relevant facts

Source: web-fetch agent, verbatim read of
https://cdn.svc.asmodee.net/production-amgcom/uploads/2025/01/SWM_Rules_Reference_Guide_1.6.0_web.pdf
Page numbers inferred from extracted numerals (verify against print).

## Ignition (p.9, p.10) — later module, not ships-only core
- End of activation: may place targeting token in special arc within keyword range.
- Start of Attack step: if token in play, MUST make ignition attack first (if able) vs a ship in that special arc.
- Ignition attack: arc = special arc; may target at extreme range; dice from special battery by range
  token -> any part of defender's ship token. Arc/LOS otherwise from attacker as normal.
- Token removed at end of Attack step or after the ignition attack.
- Hook need: "start of attack step" and "end of activation" timing windows; extra attack kind.

## Initiative (p.10)
- First player keeps initiative all game.

## Line of sight (p.10) / Measuring arc and range (p.11)
- LOS from targeting point (hull zone) or squadron base centre.
- LOS or attack range through a non-defending zone of the defender => no LOS, pick another target.
- Obstructed: LOS crosses obstacle token or a ship that is neither attacker nor defender. Squadrons never block.
- Exception: if line doesn't cross a VISIBLE part of an obstacle/ship the defender overlaps -> not obstructed.
- Range from closest point of attacking zone to closest point of defending zone; ignore defender parts outside arc.
- Targeting points only for LOS, never range. Ship/squadron always close range and distance 1 of itself.
- Ignore sliders, shield dials and frames for arc/range/distance (but NOT for overlap, see below).

## Maneuver tool (p.11) / Ship movement (p.17)
- Determine Course: straighten tool, click joints up to yaw chart values, either direction.
  Navigate command may change speed and/or yaw.
- Move Ship: first segment guides into front notches on ONE side; place ship at joint = speed.
- Ship must finish on the SAME side of the tool it started on.
- Ship cannot overlap the TOOL in its final position: if it would, reset and use the other side.
  If neither side overlaps, owner chooses side. (If both overlap -> ? see overlap/reduce speed;
  at reduced speed the ship MAY overlap the tool.)
- Joints locked once guides inserted. Speed 0 = maneuver with no movement (still resolves overlaps).
- YAW AT SPEED 0 (sidebar p.17): declare clicks+direction; insert LAST segment guides on declared
  side, click last joint, slide ship back on. If it overlaps another ship -> return to original
  position at speed 0, no yaw, both ships take overlap damage. (Needs geometry support later.)
- Premeasure with tool only during own Determine Course. Ruler premeasure any time.

## Overlapping (p.14)
- Ship over ship: temporarily reduce speed by 1 (dial unchanged), repeat down to 0 until it fits.
  Then facedown damage card to mover and to "closest" overlapped ship (undefined if several).
- Ship over squadrons: squadrons moved out, non-moving player places them touching the ship.
- Obstacles: resolve effect for mover. Squadron placed onto obstacle via overlap doesn't resolve it.
- Shield dials and frames COUNT as base for overlap; activation sliders ignored.
- Ships/squadrons move through each other freely; only final position matters.

## Obstacles (p.12)
- Asteroid: 1 faceup damage card (ship). Debris: 2 damage to one hull zone of owner's choice.
- Station: ship may discard one faceup or facedown damage card; squadron may recover 1 hull.
- Overlap = any base part on token after moving. Several obstacles: resolve in any order (owner).
- Dust field, exogorth, gravity rift, purrgil: campaign/objective obstacles (later modules).
- Standard game: 6 obstacles from one set: 3 asteroid, 2 debris, 1 station.

## Obstacle/token movement (p.13) — objectives module later.

## Obstructed (p.13)
- Attacker removes one die of its choice before rolling.

## Pass tokens (p.14) / Ship phase (p.17-18)
- Before Deploy Ships: player with fewer total ships gains difference; if that is the first player, one fewer.
- Voluntary pass by spending a token:
  - First player: has activated >=1 ship AND has fewer unactivated ships than second player.
  - Second player: does not have more unactivated ships than first player.
  - Never on consecutive turns in the same Ship Phase.
- Forced pass (no token): no unactivated ships, or prevented by effects.

## Play area (p.14)
- Any base part outside play area => destroyed (ignore sliders, dials, frames).

## Proximity mines, raid tokens (p.14-15) — later modules.

## Range and distance (p.15)
- Band dividing lines belong to the nearer band. "At" = any part in band; "beyond" = no part in band or
  closer; "within" = entire base in band. Extreme range = beyond ruler length. Ruler is 1 foot.

## Readied / ready cost (p.15) — upgrades module later.

## Round (p.15)
- Command, Ship, Squadron, Status. Game ends after 6 rounds.

## Scoring (p.15)
- Destroyed enemy ships (incl. equipped upgrades) + squadrons + victory tokens x objective value.

## Set-aside units (p.16) — objectives module later.
- If a player has set-aside units and all ships in play destroyed -> game ends immediately.

## Setup (p.16): 8 steps (see summary). Setup area 3'x4' for 6' table; whole area for 3'x3'.

## Shields (p.16)
- Per-zone dial, start at max, can't exceed max or go below 0.

## Ship (p.16-17)
- Model doesn't matter, only base. Traits referenced by effects.

## Ship activation (p.17)
1. Reveal top dial; keep it as dial, or spend for matching token.
2. Attack: up to two, different hull zones.
3. Execute maneuver.
- Each ship activates once per round.

## Errata touching these entries (not yet extracted)
- Pass tokens (SSD errata), overlapping, LOS, arc/range, size class, setup area (core + RitR errata),
  exogorth (RitR). Core/starter ships unaffected per earlier errata read.

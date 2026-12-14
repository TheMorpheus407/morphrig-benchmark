# Animation state contract

## States
The character is driven by a single state — the current clip being played — with an optional override layer for additive reactions (hits, knockbacks).

## Transitions
- Idle -> locomotion: continuous, no snapping
- locomotion -> static: allowed via one_shot clips
- Additive states (hit_*, knockback): layered over the current state without destroying it
- Death: highest priority, overrides all nonterminal states
- Respawn: restores living state from a clean reset

## Markers
- Melee hit windows and muzzle-fire events are authored inside each action in Blender.
- The runtime marker event execution is not yet exposed in the Unreal showcase (see docs/known_issues.md).

## Interruptions
- Channel/uplink/charge: interrupts return the character to a clean control pose, no teleport to clip-start.
- Blink: actor teleport happens via controller, not via baked travel.

## LOD switching
LOD0 (<20 m) -> LOD1 (>20 m) -> LOD2 (远距离). Schematic thresholds; switch via SwitchLOD().

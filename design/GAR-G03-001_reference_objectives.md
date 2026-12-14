# GAR-G03-001 | First three reference objectives (mechanics inspiration only)

Task ID: GAR-G03-001 (root `TASKS.md`, milestone GAR-G03)
Status: `IMPLEMENTED_PARTIAL` (documentation deliverable only; the row stays `[ ]`; independent Claude QA pending)
Owner approval: required for every Garage Legends creative choice in this note; each one is marked "proposal pending owner approval". Tutorial length, readability, move counts and pace are left to the owner's later review in GAR-G03-008.
Gate: Unity 6.6 smoke/regression, Level Factory schema match, level authoring and Engine integration stay BLOCKED by ENG-M24, LFX-M14 and VUF-M11 independent PASS
Author: Garage Legends Claude specialist, 2026-12-14. Source base: `Sekiph82/Garage_Legends` `197af95`.

## 1. Purpose and rules

The `TASKS.md` dependency section says the first three early-level intents are *inspired by*
Daltonbr/Match3 and must be created independently on our shared Engine ("Scene files are NOT
imported"). This note records what those three reference levels teach, in neutral terms, so that
GAR-G03-002..005 can later be authored in Level Factory without reopening the reference project.

- Nothing is imported from the reference: no C# source, no `.unity` scenes, no prefabs, sprites,
  fonts, audio or exact board layouts. Only short factual parameters (board size, budget, score
  thresholds, blocker count) and plain-language descriptions are recorded.
- Mechanics come from the shared Engine only ("No second match algorithm, custom gravity or
  special-combination solver"). This note adds no rule.
- No level numbers for Garage Legends are proposed. Final moves, goals and star thresholds come
  from Factory authoring and solver runs (GAR-G03-006/007).

## 2. Reference identification and rights

| Field | Value |
| --- | --- |
| Repository | `github.com/daltonbr/Match3` (read through the GitHub contents API, no clone) |
| Commit inspected | `026af1f6663e8656e8d12616d4d5873c8a308aa0` (committed 2026-11-22) |
| Files read | `Assets/Scenes/Level01.unity`, `Level02.unity`, `Level03.unity` (level component values only); `Assets/Scripts/Level.cs`, `LevelMoves.cs`, `LevelObstacles.cs`, `LevelTimer.cs`, `LevelType.cs`, `PieceType.cs`, `ColorType.cs`, `GameGrid.cs`; colour-sprite count in `Assets/Prefabs/NormalPiecePrefab.prefab` |
| Licence observed | The repository root now has an MIT `LICENSE` (copyright Dalton Lima, added upstream on 2026-11-22). Third-party parts of the project may carry their own terms |
| Our position | **Mechanics inspiration only.** Garage Legends `TASKS.md` (written before that file appeared) says the repo "does not currently establish permission for code/asset reuse". This note does not rely on the MIT licence. Whether it changes anything is an owner/legal decision (GAR-G00-009, GAR-G11-001); nothing here asks for reuse |

## 3. What each reference level teaches

All three levels use the same six piece colours (six colour sprites on the shared normal-piece
prefab; no scene overrides the count) and random fill except where noted.

<!-- REFERENCE-TABLE:BEGIN -->
| Level | Kind | Board (w x h) | Budget | Win condition | 1/2/3-star score | Pre-placed blockers |
| --- | --- | --- | --- | --- | --- | --- |
| Level01 | Moves | 6x7 | 14 moves | score >= 15000 when moves run out | 15000/18000/21000 | 0 |
| Level02 | Obstacle | 9x9 | 15 moves | clear every blocker before moves run out | 10000/20000/30000 | 9 |
| Level03 | Timer | 8x8 | 90 seconds | score >= 50000 when time runs out | 50000/60000/75000 | 0 |
<!-- REFERENCE-TABLE:END -->

Plain-language lessons (our own analysis, not upstream text):

1. **Level01: swap, 3-in-a-row, cascades, one number goal.** Small board, no blockers, target
   equal to the 1-star threshold. The goal is an abstract score, with no visible object to fill.
2. **Level02: first blocker, countable goal.** Nine immovable "bubble" blockers sit in a staggered
   band across the middle of the board, mostly next to open cells. A blocker breaks when a piece
   in an orthogonally adjacent cell is cleared. The goal counter is "blockers left". Winning early
   converts each unused move into a fixed score bonus.
3. **Level03: time pressure.** Same score idea as Level01 on a larger board under a 90-second
   clock. No new piece or blocker.

Shared mechanics in all three: a 4-match creates a row or column clearer (direction follows the
swap axis; a 4-match made by a cascade, with no swap, falls back to an unseeded random call, and
the cell that receives the special is also chosen at random); a match of 5 or more creates a
colour clearer; swapping a colour clearer with a coloured piece clears every piece of that colour.
Specials appear in all three levels but no level teaches them explicitly.

## 4. Translation into Garage Legends level intents

`TASKS.md` fixes our teaching order for GAR-G03-002..005. It differs from the reference order on
purpose. No new task IDs are created.

| Our level | Row | Teaching goal (from TASKS.md) | Reference idea reused | What changes for Garage Legends |
| --- | --- | --- | --- | --- |
| L1 | GAR-G03-002 | Guided 3-match swap, hand/pointer hint, valid move list | Ref Level01: small board, no blockers, one goal | Moves-based with a visible collect goal instead of a score target. Example only: collect a number of wrench pieces (proposal pending owner approval; piece set is GAR-G01-009). Controlled opening, not random fill |
| L2 | GAR-G03-003 | 4-match and line special, controlled start | Shared 4-match rule | Opening layout must guarantee one 4-match. Special direction and placement come from the Engine, never from an unseeded random call |
| L3 | GAR-G03-004 | 5-match and colour special, or a second goal | Ref Level03 "same goal, bigger board" step | **No countdown.** Timed play is an optional mode that stays OFF (GAR-G12-011); time pressure becomes a moves budget |
| L4 | GAR-G03-005 | First title-specific obstacle or restoration objective | Ref Level02: adjacent-clear blocker with a "left" counter | Example only: rust patches cleared by adjacent matches, with a "rust left" counter; clearing all of them shows the first car panel restored (proposal pending owner approval; obstacle set is GAR-G01-010). Restoration is presentation through `ProgressAction` only, no rule fork |

The FTUE envelope in GAR-G03-009 applies to all four: teach swap, special and goal in L1-L3 only,
idle legal hint, interruption-safe save, at most two booster recommendations after repeated losses,
and no ads, IAP prompts, tracking or forced monetization.

## 5. Candidate Engine mapping (not frozen)

Observed on `Sekiph82/MATCH3_ENGINE` `origin/main` `c1c6118` (2026-12-14). The Engine contract is
**not frozen** until ENG-M24 PASS, so every row is `NOT_VERIFIED`. The pinned contract comes from
GAR-G00-002.

| Reference concept | Candidate shared concept | Status |
| --- | --- | --- |
| Score-target win | Score drives stars only; the win comes from a goal (`GoalKind.CollectPiece` for L1) | NOT_VERIFIED |
| "Clear every blocker" | `GoalKind.ClearObstacle` plus an Engine obstacle capability ID | NOT_VERIFIED |
| Leftover-move bonus | Engine post-win `ConvertLeftoverMoves` policy option | NOT_VERIFIED; whether it is enabled is a GAR-G07 economy decision |
| Timer loss | Engine terminal outcomes exist, but Timed mode stays OFF | NOT_VERIFIED; not adopted |
| Random special direction | Engine-owned deterministic, seeded special creation | NOT_VERIFIED; reference behaviour not adopted |

## 6. Open items (not decided here)

- Piece, obstacle and restoration art (wrench, rust, car panel): GAR-G01-*, the VUF approved
  catalog and owner art approval. All names above remain proposals pending owner approval.
- Engine goal, obstacle and special IDs: from the Engine contract pinned in GAR-G00-002.
- Whether the upstream MIT licence changes the Daltonbr rule in `TASKS.md`: owner/legal decision.

## 7. Acceptance status for GAR-G03-001

| Acceptance clause (TASKS.md) | Status | Evidence / reason |
| --- | --- | --- |
| Review reference Level01-03 without copying protected C#, scenes or assets | IMPLEMENTED_PARTIAL | This document; `tools/check_design_docs.py` scans it for pasted C#/scene YAML and exact layouts; independent QA pending |
| Version/commit identification | IMPLEMENTED_PARTIAL | Section 2 pins the reference commit; our base `197af95`; Engine observation `c1c6118` |
| No divergence from engine rules | IMPLEMENTED_PARTIAL | Sections 4-5 add no rule; final check needs the frozen Engine (ENG-M24) |
| Matching Level Factory schema where applicable | BLOCKED | Needs LFX-M14 PASS schema |
| Title-specific smoke/regression in Unity 6.6, positive/negative tests | BLOCKED | No game Unity project until GAR-G00 (ENG-M24, LFX-M14, VUF-M11) |
| Drive-linked audit proof | NOT_VERIFIED | Evidence location under the Claude-only workflow is for the Master/owner to confirm |

The checkbox stays `[ ]` until every clause above is met by real evidence and an independent reviewer.

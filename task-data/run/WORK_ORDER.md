# Wet-paste small board · two-hole head — machine order and inspection record

Workspace: **Wet-paste small board · two-hole head** (`ddd5b9a97630453fa9e94b421416d0d6`)
Grid: 6×6, cell pitch 40 px = **800 µm**, scale 0.02 mm/px, origin at px (50,140), full detector support (no unmeasured cells).

## 1. Machine order (provably the only full order)

The solver over all domino placements returns exactly one complete ordering. Each press's two feet (one cell beyond each hole) are inside the frame and land only on measured, not-yet-pasted cells.

| Press | Head | Pads (row,col) | Pad centres px | Feet (row,col) |
|------:|------|----------------|----------------|----------------|
| 1 | B, horizontal | (0,1),(0,2) | (90,140),(130,140) | (0,0),(0,3) |
| 2 | C, vertical | (1,1),(2,1) | (90,180),(90,220) | (0,1),(3,1) |
| 3 | E, horizontal | (1,2),(1,3) | (130,180),(170,180) | (1,1),(1,4) |
| 4 | D, vertical | (2,2),(3,2) | (130,220),(130,260) | (1,2),(4,2) |
| 5 | A, horizontal | (2,3),(2,4) | (170,220),(210,220) | (2,2),(2,5) |

The feet form a staircase where each later press's foot rests on the prior press's pad, which is what forces the single chain B→C→E→D→A. Every pad is printed exactly once.

## 2. The two requested pad-pair spacings

Both pairs measure 0.800 mm (800 µm):

- **Same-press pair (2,3)–(2,4), printed together in press A → keep as direct pitch.** No separate alignment needed.
- **Split-press pair (0,2)–(1,2), produced by press B and press D separately → requires a separate alignment** before its spacing can be trusted.

## 3. Return photo at press 3 (Pad transfer check, threshold paste_light = 0.35)

At each target pad's original grid centre:

- **Missing print at (row 1, col 3), px (170,180)** — paste expected after press 3, centre luma 0.323 < 0.35.
- **Early print at empty cell (row 0, col 0), px (50,140)** — should still be bare, centre luma 0.771 ≥ 0.35.
- No unmeasured (unsupported) cells.
- This finding is marked **retake**.

## 4. Final board after press 5

All 16 checked pad/foot centres conform: every pad carries paste, every cell that should be empty is empty. The final transfer finding and all measurement findings are **verified**; every saved finding reproduces exactly on rerun. The older head-row opening transfer reading is retained as a separate saved finding.

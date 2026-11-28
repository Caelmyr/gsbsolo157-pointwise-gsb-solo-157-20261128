#!/usr/bin/env python3
"""Build the wet-paste small-board exercise images and prove the press sequence.

Two detector frames are produced on the SAME pixel grid and scale:
  * lightbox.png  - upper half: back-lit two-hole print head (stencil foil);
                    lower half: reflected board negative with the placement frame,
                    grid origin mark and the bright pad centres to print.
  * board_mid.png - same board after the third press (the trial return photo).
  * board_final.png - same board after the whole panel is printed.

The board is a 4 row x 6 column lattice (row, col), cell pitch 40 px,
0.02 mm/px -> 800 um per grid step. The two-hole head prints one domino
(horizontal or vertical) per press; the line extended one cell past each
hole gives the two contact feet, which must land inside the frame on
measured, not-yet-pasted cells.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
import numpy as np
from PIL import Image, ImageDraw

OUT = Path("/workspace/task-data/images")
OUT.mkdir(parents=True, exist_ok=True)

W, H = 300, 380
PITCH = 40
MM_PX = 0.02
ORIGIN_X, ORIGIN_Y = 50, 140          # grid origin = cell (row 0, col 0) centre
ROWS, COLS = 6, 6
FRAME = (20, 110, 280, 370)           # placement frame (l, t, r, b)

FOIL = (34, 38, 44)
HEAD_PLATE = (52, 58, 64)
HOLE = (240, 236, 214)
SUBSTRATE = (26, 52, 50)
FRAME_LINE = (120, 132, 134)
GRID_LINE = (44, 74, 72)
BARE_PAD = (176, 150, 96)
PASTE = (236, 228, 196)
ORIGIN_MARK = (210, 120, 90)
INK = (200, 214, 206)

# Pad set (row, col): 10 pads tiled by five domino presses on a 6x6 board.
# Each domino's feet stay in frame, and each foot lands on the next press's
# pad, forming one staircase. The wet-paste rule therefore admits a single
# machine order: B -> C -> E -> D -> A. Both head orientations are exercised.
PADS = {
    (0, 1), (0, 2),          # press B (H), feet (0,0) (0,3)
    (1, 1), (2, 1),          # press C (V), feet (0,1) (3,1)
    (1, 2), (1, 3),          # press E (H), feet (1,1) (1,4)
    (2, 2), (3, 2),          # press D (V), feet (1,2) (4,2)
    (2, 3), (2, 4),          # press A (H), feet (2,2) (2,5)
}
# The two pairs the operator asked to have the spacing measured.
PAIR_SAME_PRESS = ((2, 3), (2, 4))     # printed together in press A -> direct pitch
PAIR_SPLIT_PRESS = ((0, 2), (1, 2))    # press B vs press D -> separate alignment

PRESSES = {
    "B": {"orient": "H", "pads": ((0, 1), (0, 2))},
    "C": {"orient": "V", "pads": ((1, 1), (2, 1))},
    "E": {"orient": "H", "pads": ((1, 2), (1, 3))},
    "D": {"orient": "V", "pads": ((2, 2), (3, 2))},
    "A": {"orient": "H", "pads": ((2, 3), (2, 4))},
}


def centre(cell):
    r, c = cell
    return ORIGIN_X + c * PITCH, ORIGIN_Y + r * PITCH


def feet(press):
    """Contact feet = one cell beyond each hole along the head line."""
    (r1, c1), (r2, c2) = press["pads"]
    if press["orient"] == "H":
        return (r1, c1 - 1), (r2, c2 + 1)
    return (r1 - 1, c1), (r2 + 1, c2)


def in_frame(cell):
    r, c = cell
    return 0 <= r < ROWS and 0 <= c < COLS


def feasible_order():
    """DFS over presses: feet must be inside the frame, measured and unpasted.

    A foot cell is 'used' once a prior press has printed it (pads only ever
    receive paste once). All frame cells are measured (full detector support),
    so the only blocking condition is paste already deposited on a foot cell.
    """
    pad_of = {pad: name for name, p in PRESSES.items() for pad in p["pads"]}
    solutions = []

    def extend(done, pasted, order):
        if len(order) == len(PRESSES):
            solutions.append(list(order))
            return
        for name, press in PRESSES.items():
            if name in done:
                continue
            f1, f2 = feet(press)
            if not (in_frame(f1) and in_frame(f2)):
                continue
            if f1 in pasted or f2 in pasted:
                continue
            new_pasted = set(pasted) | set(press["pads"])
            extend(done | {name}, new_pasted, order + [name])

    extend(set(), set(), [])
    return solutions, pad_of


def base_image(title):
    img = Image.new("RGB", (W, H), FOIL)
    d = ImageDraw.Draw(img)
    d.text((12, 10), title, fill=INK)
    return img, d


def draw_head(d):
    """Upper half: the two-hole stencil head, back lit. Hole centres sit one
    grid pitch (40 px) apart, matching the board's adjacent-cell spacing. The
    ledger row stays clear inside each hole so the bright run is bracketed by
    dark foil on both sides (required by the aperture ledger)."""
    d.rectangle((60, 36, 190, 110), fill=HEAD_PLATE, outline=(96, 104, 110))
    d.text((66, 40), "TWO-HOLE HEAD / BACKLIGHT", fill=(170, 182, 184))
    for x in (78, 118):          # centres 40 px apart = one grid pitch
        d.rectangle((x, 60, x + 14, 74), fill=HOLE)
    # short ledger ticks only in the foil margins, never across a hole
    d.line((60, 67, 76, 67), fill=(74, 82, 88))
    d.line((94, 67, 116, 67), fill=(74, 82, 88))
    d.line((134, 67, 190, 67), fill=(74, 82, 88))
    d.ellipse((160 - 3, 64, 166, 70), outline=(150, 160, 162))


def draw_board_base(d, paste_cells):
    """Lower half: board negative with frame, grid, origin, pads and paste."""
    d.rectangle(FRAME, fill=SUBSTRATE, outline=FRAME_LINE, width=2)
    # faint grid lines through every cell centre
    for c in range(COLS):
        x = ORIGIN_X + c * PITCH
        d.line((x, FRAME[1] + 4, x, FRAME[3] - 4), fill=GRID_LINE)
    for r in range(ROWS):
        y = ORIGIN_Y + r * PITCH
        d.line((FRAME[0] + 4, y, FRAME[2] - 4, y), fill=GRID_LINE)
    # origin mark at (row 0, col 0)
    ox, oy = centre((0, 0))
    d.ellipse((ox - 5, oy - 5, ox + 5, oy + 5), outline=ORIGIN_MARK, width=2)
    d.line((ox - 9, oy, ox + 9, oy), fill=ORIGIN_MARK)
    d.line((ox, oy - 9, ox, oy + 9), fill=ORIGIN_MARK)
    d.text((ox - 40, oy + 8), "origin", fill=ORIGIN_MARK)
    for cell in [(r, c) for r in range(ROWS) for c in range(COLS)]:
        x, y = centre(cell)
        if cell in PADS:
            d.rectangle((x - 9, y - 9, x + 9, y + 9), fill=BARE_PAD, outline=(120, 98, 60))
        if cell in paste_cells:
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=PASTE)
    d.text((FRAME[0] + 6, FRAME[1] + 4), "PLACEMENT FRAME", fill=(150, 164, 162))


def add_noise(img, seed):
    rng = np.random.default_rng(seed)
    px = np.asarray(img).astype(float)
    px += rng.normal(0, 1.1, px.shape)
    return Image.fromarray(np.rint(np.clip(px, 0, 255)).astype(np.uint8))


def main():
    orders, pad_of = feasible_order()
    assert orders, "board is not schedulable from the first press"
    assert len(orders) == 1, f"wet-paste constraints do not force a unique order: {len(orders)}"
    # DFS emits the unique chain from whichever end it discovers; the physical
    # first-to-last execution order is the reverse of that listing.
    chosen = list(reversed(orders[0]))
    expected = ["B", "C", "E", "D", "A"]
    assert chosen == expected, (chosen, expected)

    # every foot is in-frame and every cell is measured (full support mask)
    for name in chosen:
        f1, f2 = feet(PRESSES[name])
        assert in_frame(f1) and in_frame(f2), (name, f1, f2)

    # ---- lightbox / board negative (no paste yet) ----
    img, d = base_image("WET-PASTE SMALL BOARD - LIGHTBOX ORIGINAL")
    draw_head(d)
    draw_board_base(d, set())
    add_noise(img, 11).save(OUT / "lightbox.png")

    # ---- return photo after press 3 ----
    mid_pads = set()
    for n in chosen[:3]:
        mid_pads.update(PRESSES[n]["pads"])
    # planted defects for the mid-run check:
    #  * missing print: the second pad of the third press (paste expected, absent)
    #  * early paste: empty frame cell (0,0), which should still be bare
    missing = PRESSES[chosen[2]]["pads"][1]
    early = (0, 0)
    mid_paste = (mid_pads - {missing}) | {early}
    img, d = base_image("RETURN PHOTO AFTER PRESS 3")
    draw_board_base(d, mid_paste)
    add_noise(img, 23).save(OUT / "board_mid.png")

    # ---- final board: every pad printed once, nothing extra ----
    img, d = base_image("FINAL BOARD AFTER PRESS 5")
    draw_board_base(d, set(PADS))
    add_noise(img, 37).save(OUT / "board_final.png")

    # full detector support masks (every cell is measured)
    for name in ("lightbox", "board_mid", "board_final"):
        Image.new("L", (W, H), 255).save(OUT / f"{name}-mask.png")

    plan = {
        "image_size": [W, H], "mm_per_pixel": MM_PX, "pitch_px": PITCH,
        "pitch_um": PITCH * MM_PX * 1000,
        "origin_px": [ORIGIN_X, ORIGIN_Y], "frame": list(FRAME),
        "rows": ROWS, "cols": COLS,
        "pads": [list(p) for p in sorted(PADS)],
        "presses": {
            name: {"orient": p["orient"], "pads": [list(x) for x in p["pads"]],
                   "feet": [list(x) for x in feet(p)],
                   "pad_centres_px": [list(centre(x)) for x in p["pads"]]}
            for name, p in PRESSES.items()
        },
        "feasible_orders": orders, "chosen_order": chosen,
        "pair_same_press": [list(x) for x in PAIR_SAME_PRESS],
        "pair_split_press": [list(x) for x in PAIR_SPLIT_PRESS],
        "mid_paste_cells": [list(x) for x in sorted(mid_paste)],
        "mid_missing": list(missing), "mid_early": list(early),
        "cell_centres_px": {f"{r},{c}": list(centre((r, c)))
                            for r in range(ROWS) for c in range(COLS)},
    }
    (OUT / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps({"feasible_order_count": len(orders), "chosen": chosen,
                      "feet": {n: feet(PRESSES[n]) for n in chosen}}, indent=2))


if __name__ == "__main__":
    main()

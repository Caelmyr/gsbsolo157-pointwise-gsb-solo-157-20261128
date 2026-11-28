#!/usr/bin/env python3
"""Search domino tilings of the 5x5 frame for a layout whose wet-paste
foot rule admits exactly one full press order. A press is legal when both
feet (one cell beyond each hole) are in frame and on unpasted cells."""
import itertools
import sys

sys.path.insert(0, "/opt/pointwise-env/site-packages")

N = 5


def dominoes():
    out = []
    for r in range(N):
        for c in range(N):
            if c + 1 < N:
                pads = ((r, c), (r, c + 1))
                feet = ((r, c - 1), (r, c + 2))
                out.append(("H", pads, feet))
            if r + 1 < N:
                pads = ((r, c), (r + 1, c))
                feet = ((r - 1, c), (r + 2, c))
                out.append(("V", pads, feet))
    return out


DOMS = dominoes()


def feet_in_frame(feet):
    return all(0 <= r < N and 0 <= c < N for r, c in feet)


def count_orders(chosen):
    pads_of = {p: i for i, d in enumerate(chosen) for p in d[1]}
    results = []

    def extend(used, pasted, order):
        if len(order) == len(chosen):
            results.append(tuple(order))
            return
        for i, d in enumerate(chosen):
            if i in used:
                continue
            if any(f in pasted for f in d[2]):
                continue
            extend(used | {i}, pasted | set(d[1]), order + [i])

    extend(set(), set(), [])
    return results, pads_of


def main():
    candidates = [d for d in DOMS if feet_in_frame(d[2])]
    found = []
    for combo in itertools.combinations(range(len(candidates)), 5):
        chosen = [candidates[i] for i in combo]
        allpads = [p for d in chosen for p in d[1]]
        if len(set(allpads)) != 10:          # disjoint dominoes, 10 distinct pads
            continue
        orient_h = sum(1 for d in chosen if d[0] == "H")
        orient_v = 5 - orient_h
        if orient_h < 2 or orient_v < 2:    # head must be used both ways
            continue
        orders, pads_of = count_orders(chosen)
        if len(orders) != 1:
            continue
        # require at least one foot to rest on another domino's pad (a real block)
        blocked = any(f in pads_of for d in chosen for f in d[2])
        if not blocked:
            continue
        found.append((chosen, orders[0]))
        if len(found) >= 8:
            break
    for chosen, order in found:
        pads_of = {p: i for i, d in enumerate(chosen) for p in d[1]}
        print("UNIQUE ORDER:", order)
        for i in order:
            d = chosen[i]
            fb = [(f, ("pad-of-" + str(pads_of[f])) if f in pads_of else "empty") for f in d[2]]
            print(f"  press {i} {d[0]} pads={list(d[1])} feet={fb}")
        print()
    print("found", len(found), "unique-order layouts")


if __name__ == "__main__":
    main()

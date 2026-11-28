#!/usr/bin/env python3
"""Verify paste presence at every target pad's original grid centre, plus the
feet cells, using the existing bright-paste threshold (0.35 linear luma).

For the mid-run and final return photos it checks, per cell:
  * pads that should already carry paste -> missing print if dark;
  * cells that should still be empty -> early print if bright.
Missing detector support is recorded separately as 缺测 (none here, full mask).
It also saves a named spot reading for every checked target centre so the
evidence is retained in the survey.
"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")

BASE = "http://127.0.0.1:8209"
IMG = Path("/workspace/task-data/images")
RUN = Path("/workspace/task-data/run")
PLAN = json.loads((IMG / "plan.json").read_text())
SUMMARY = json.loads((RUN / "run-summary.json").read_text())
PASTE_LIGHT = 0.35


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read().decode()}") from exc


def luma_at(capture_id, x, y):
    data = call("GET", f"/api/captures/{capture_id}/read?x={x}&y={y}&radius=0")
    rgb = data["centre_rgb"]
    if rgb is None:
        return None, data
    # match the workbench sRGB->linear luma convention
    import numpy as np
    lin = np.where(np.array(rgb) / 255.0 <= 0.04045,
                   np.array(rgb) / 255.0 / 12.92,
                   ((np.array(rgb) / 255.0 + 0.055) / 1.055) ** 2.4)
    return float(lin @ np.array([0.2126729, 0.7151522, 0.0721750])), data


def save_spot(capture_id, title, x, y):
    obs = call("POST", f"/api/captures/{capture_id}/spots", {"title": title, "x": x, "y": y, "radius": 0})
    return obs


def main():
    ids = SUMMARY["capture_ids"]
    centres = PLAN["cell_centres_px"]
    order = PLAN["chosen_order"]
    presses = PLAN["presses"]

    # expected paste set after each press count
    pads_by_step = []
    acc = set()
    for n in order:
        acc.update(tuple(p) for p in presses[n]["pads"])
        pads_by_step.append(set(acc))
    mid_expected = pads_by_step[2]          # after press 3
    final_expected = set(tuple(p) for p in PLAN["pads"])
    mid_missing = tuple(PLAN["mid_missing"])
    mid_early = tuple(PLAN["mid_early"])

    report = {"threshold_paste_light": PASTE_LIGHT, "mid": {}, "final": {}, "unmeasured": []}

    for stage, cap_key, expected, planted in (
        ("mid", "mid", mid_expected, {"missing": mid_missing, "early": mid_early}),
        ("final", "fin", final_expected, {"missing": None, "early": None}),
    ):
        cap = ids[cap_key]
        checked = []
        # every pad cell plus every foot cell inside the frame
        all_cells = sorted(set(tuple(p) for p in PLAN["pads"]) |
                           {tuple(f) for n in order for f in presses[n]["feet"]})
        for cell in all_cells:
            x, y = centres[f"{cell[0]},{cell[1]}"]
            luma, raw = luma_at(cap, x, y)
            if luma is None:
                report["unmeasured"].append([stage, list(cell), [x, y]])
                continue
            bright = luma >= PASTE_LIGHT
            should_have = cell in expected
            entry = {"cell": list(cell), "xy": [x, y], "luma": round(luma, 4),
                     "bright_paste": bright, "paste_expected_now": should_have}
            if should_have and not bright:
                entry["finding"] = "MISSING PRINT"
            elif (not should_have) and bright:
                entry["finding"] = "EARLY PRINT"
            else:
                entry["finding"] = "OK"
            checked.append(entry)
            save_spot(cap, f"{stage} cell r{cell[0]}c{cell[1]} ({entry['finding']})", x, y)
        report[stage]["cells"] = checked
        report[stage]["errors"] = [e for e in checked if e["finding"] != "OK"]
        report[stage]["planted"] = planted

    (RUN / "verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"mid_errors": report["mid"]["errors"],
                      "final_errors": report["final"]["errors"],
                      "unmeasured": report["unmeasured"]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

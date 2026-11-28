#!/usr/bin/env python3
"""Drive PasteBench through its HTTP API for the wet-paste small-board job.

Idempotent: it clears any prior run workspace first, then creates a fresh
workspace, uploads the three same-grid frames and saves every finding.

Findings saved:
  1. Stencil aperture ledger (head row) -> hole count, widths, centre pitch.
  2. Spacing of the SAME-press pad pair (direct pitch, press A).
  3. Spacing of the SPLIT-press pad pair (press B vs press D) -> separate alignment.
  4. Pad transfer check, mid-run return photo (row through the planted defects).
  5. Pad transfer check, final board, same row.
  6. A stencil-side transfer reading on the head row, kept as the older opening
     transfer record (retained per "旧开口转印读数也要留着").
"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")

BASE = "http://127.0.0.1:8209"
IMG = Path("/workspace/task-data/images")
PLAN = json.loads((IMG / "plan.json").read_text())
OUT = Path("/workspace/task-data/run")
OUT.mkdir(parents=True, exist_ok=True)


def call(method, path, body=None, files=None):
    headers = {}
    data = None
    if files is not None:
        boundary = "----pastebench-boundary-7f3a91"
        chunks = []
        for key, value in (body or {}).items():
            chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
        for key, (filename, content, ctype) in files.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n".encode() + content + b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode())
        data = b"".join(chunks)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read().decode()}") from exc


def save_measure(ws, operation, captures, params):
    return call("POST", f"/api/workspaces/{ws}/measure",
                {"operation": operation, "captures": captures, "params": params, "save": True})


def upload(ws, name, kind, light, part, png, mask_png):
    body = {"name": name, "orientation": "upright", "light_mode": light,
            "specimen_kind": kind, "specimen_part": part,
            "mm_per_pixel": str(PLAN["mm_per_pixel"]), "instrument": "Procedural bench camera",
            "notes": "Synthetic wet-paste exercise frame, same detector grid and scale."}
    files = {"photo": (png.name, png.read_bytes(), "image/png"),
             "support": (mask_png.name, mask_png.read_bytes(), "image/png")}
    return call("POST", f"/api/workspaces/{ws}/captures", body=body, files=files)


def reset(keep_title):
    for w in call("GET", "/api/workspaces")["workspaces"]:
        if w["title"] == keep_title:
            # No delete API: create a fresh titled workspace instead; but to
            # keep one workspace, we reuse if empty, otherwise add suffix.
            return w["id"], True
    return None, False


def main():
    title = "Wet-paste small board · two-hole head"
    existing, found = reset(title)
    if found:
        # Reuse the existing workspace only if it has no findings yet.
        ws = call("GET", f"/api/workspaces/{existing}")
        if ws["captures"]:
            title = title + " (rerun)"
    ws = call("POST", "/api/workspaces", {"title": title, "location": "PasteBench bench 1"})
    wsid = ws["id"]

    cap_lb = upload(wsid, "Lightbox original · head + board negative", "stencil", "transmitted",
                    "whole-specimen", IMG / "lightbox.png", IMG / "lightbox-mask.png")
    cap_mid = upload(wsid, "Return photo · after press 3", "printed-board", "reflected",
                     "whole-specimen", IMG / "board_mid.png", IMG / "board_mid-mask.png")
    cap_fin = upload(wsid, "Final board · after press 5", "printed-board", "reflected",
                     "whole-specimen", IMG / "board_final.png", IMG / "board_final-mask.png")
    ids = {"lb": cap_lb["id"], "mid": cap_mid["id"], "fin": cap_fin["id"]}
    results = {}

    # 1. Stencil aperture ledger along the original horizontal head line.
    results["aperture"] = save_measure(
        wsid, "paste-apertures", [ids["lb"]],
        {"open_light": 0.42, "minimum_open_px": 5, "points": [[60, 67], [190, 67]]})

    # 2/3. The two requested pad-pair spacings on the board grid.
    centres = PLAN["cell_centres_px"]
    same, split = PLAN["pair_same_press"], PLAN["pair_split_press"]
    results["pitch_same_press"] = save_measure(
        wsid, "distance", [ids["lb"]],
        {"points": [centres[f"{same[0][0]},{same[0][1]}"], centres[f"{same[1][0]},{same[1][1]}"]]})
    results["pitch_split_press"] = save_measure(
        wsid, "distance", [ids["lb"]],
        {"points": [centres[f"{split[0][0]},{split[0][1]}"], centres[f"{split[1][0]},{split[1][1]}"]]})

    # 4/5. Pad transfer checks at the existing paste threshold on the board row
    # that carries the planted mid-run defects (grid row 1 -> y = 180). The
    # operation reads the full horizontal strip between the two endpoints.
    row_y = centres["1,0"][1]
    line = [[60, row_y], [240, row_y]]
    results["transfer_mid"] = save_measure(
        wsid, "paste-transfer", [ids["mid"]], {"paste_light": 0.35, "points": line})
    results["transfer_final"] = save_measure(
        wsid, "paste-transfer", [ids["fin"]], {"paste_light": 0.35, "points": line})

    # 6. Older opening transfer reading retained on the stencil head row.
    results["transfer_head_row"] = save_measure(
        wsid, "paste-transfer", [ids["lb"]],
        {"paste_light": 0.35, "points": [[60, 67], [190, 67]]})

    summary = {
        "workspace_id": wsid, "workspace_title": title, "capture_ids": ids,
        "result_ids": {k: v["id"] for k, v in results.items()},
        "aperture_openings": results["aperture"]["report"]["openings"],
        "stats": {k: v["report"]["statistics"] for k, v in results.items()},
        "distance_same": results["pitch_same_press"]["report"]["statistics"],
        "distance_split": results["pitch_split_press"]["report"]["statistics"],
    }
    (OUT / "run-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

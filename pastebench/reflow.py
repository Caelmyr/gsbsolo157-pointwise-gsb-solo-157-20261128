"""Discrete reflow thermal planning and independent oven-record verification.

A work card describes a three-mode hot plate (top heat, bottom heat, forced
air): one mode is selected by the whole board for each ten-second beat.  Each
probe walks from its last integer reading toward that mode's calibrated
equilibrium temperature by a calibrated fraction of the remaining distance;
the beat reading is the nearest whole degree, with 0.5 rounded up.

The planner searches single-pass mode schedules.  Every solder position must
hold one continuous liquidus run, never exceed its peak limit and cool to its
release temperature before leaving the heat zone.  The optional top light
window and back adhesive seat are only listed on a board type when their own
probe respects its limit for the whole run.
"""

from math import floor

from .values import InputError, integer, member, text_value, value_range

MODES = ("top", "bottom", "air")
MODE_TITLES = {"top": "Upper heat", "bottom": "Lower heat", "air": "Forced air"}
MAX_BEATS = 80
MAX_SEARCH_STATES = 300_000
TEMPERATURE_FLOOR, TEMPERATURE_CEILING = -40, 450
RATIO_FLOOR, RATIO_CEILING = 0.01, 0.99


def round_half_up(value):
    """Nearest whole degree; an exact half degree steps toward the hotter side."""
    return floor(value + 0.5)


def _ratio(value, label):
    return value_range(value, label, RATIO_FLOOR, RATIO_CEILING)


def _temperature(value, label):
    return integer(value, label, TEMPERATURE_FLOOR, TEMPERATURE_CEILING)


def _named(value, label, taken):
    name = text_value(value, label, 48)
    if name in taken:
        raise InputError(f"{label} names must be unique.")
    taken.add(name)
    return name


def parse_card(data):
    """Validate a work card payload and return a normalised, JSON-safe card."""
    if not isinstance(data, dict):
        raise InputError("The reflow work card must be an object.")
    card = {}
    card["title"] = text_value(data.get("title", ""), "Work card title", 100)
    card["paste"] = text_value(data.get("paste", ""), "Solder paste designation", 80)
    card["beat_seconds"] = integer(data.get("beat_seconds", 10), "Beat duration (seconds)", 1, 600)
    card["final_air_beats"] = integer(data.get("final_air_beats", 0), "Required closing forced-air beats", 0, 40)
    modes_raw = data.get("modes")
    if not isinstance(modes_raw, dict) or not set(MODES).issubset(modes_raw):
        raise InputError("Provide calibration entries for upper heat, lower heat and forced air.")
    names = set()
    modes = {}
    for key in MODES:
        entry = modes_raw[key]
        if not isinstance(entry, dict):
            raise InputError(f"Each mode calibration on the {MODE_TITLES[key]} card row must be an object.")
        modes[key] = {
            "name": _named(entry.get("name", MODE_TITLES[key]), f"{MODE_TITLES[key]} mode name", names),
        }
    card["modes"] = modes
    probes_raw = data.get("probes")
    if not isinstance(probes_raw, list) or not probes_raw:
        raise InputError("List at least one thermocouple probe on the work card.")
    if len(probes_raw) > 12:
        raise InputError("A work card supports at most twelve probes.")
    taken = set()
    probes = []
    for item in probes_raw:
        if not isinstance(item, dict):
            raise InputError("Each probe row must be an object.")
        probe = {
            "name": _named(item.get("name", ""), "Probe row name", taken),
            "entry": _temperature(item.get("entry"), f"{item.get('name', 'probe')} entry actual temperature"),
            "equilibrium": {},
            "ratio": {},
        }
        for key in MODES:
            calib = item.get(key)
            if not isinstance(calib, dict):
                raise InputError(f"Give probe {probe['name']} equilibrium and ratio calibration for every mode.")
            probe["equilibrium"][key] = _temperature(calib.get("equilibrium"),
                                                     f"{probe['name']} {MODE_TITLES[key]} equilibrium temperature")
            probe["ratio"][key] = _ratio(calib.get("ratio"), f"{probe['name']} {MODE_TITLES[key]} approach ratio")
        probes.append(probe)
    card["probes"] = probes
    probe_names = {probe["name"] for probe in probes}

    def reference(value, label):
        name = member(value, probe_names, label)
        return next(probe for probe in probes if probe["name"] == name)

    pads_raw = data.get("pads")
    if not isinstance(pads_raw, list) or not pads_raw:
        raise InputError("List at least one solder position on the paste specification.")
    if len(pads_raw) > 24:
        raise InputError("A work card supports at most twenty-four solder positions.")
    pads = []
    used = set()
    for item in pads_raw:
        if not isinstance(item, dict):
            raise InputError("Each solder position must be an object.")
        probe = reference(item.get("probe"), "Solder position probe")
        liquidus = _temperature(item.get("liquidus"), "Paste liquidus temperature")
        peak = _temperature(item.get("peak"), "Solder position peak limit")
        release = _temperature(item.get("release"), "Solder position release temperature")
        if not release < liquidus <= peak:
            raise InputError("Each solder position needs release < liquidus <= peak.")
        if not probe["entry"] <= release:
            raise InputError(f"{item.get('name', 'A solder position')} must enter at or below its release temperature.")
        pads.append({
            "name": _named(item.get("name", ""), "Solder position name", used),
            "probe": probe["name"],
            "liquidus": liquidus,
            "peak": peak,
            "release": release,
            "liquidus_beats": integer(item.get("liquidus_beats", 1), "Required continuous liquidus beats", 1, MAX_BEATS),
        })
    card["pads"] = pads
    attachments_raw = data.get("attachments") or []
    if not isinstance(attachments_raw, list) or len(attachments_raw) > 4:
        raise InputError("List the optional attachments as up to four card rows.")
    attachments = []
    used = set()
    for item in attachments_raw:
        if not isinstance(item, dict):
            raise InputError("Each attachment row must be an object.")
        limit = _temperature(item.get("limit"), "Attachment temperature limit")
        attachments.append({
            "name": _named(item.get("name", ""), "Attachment name", used),
            "face": member(item.get("face"), ("top", "back"), "Attachment face"),
            "probe": reference(item.get("probe"), "Attachment probe")["name"],
            "limit": limit,
        })
    card["attachments"] = attachments
    card["max_beats"] = integer(data.get("max_beats", 48), "Maximum planned beats", max(1, card["final_air_beats"]), MAX_BEATS)
    if card["final_air_beats"] >= card["max_beats"]:
        raise InputError("Keep heat beats before the required closing forced-air beats.")
    return card


def step_temperature(previous, equilibrium, ratio):
    """One calibrated beat of first-order approach, snapped on the beat."""
    return round_half_up(previous + ratio * (equilibrium - previous))


def simulate(card, schedule):
    """Return per-beat mode and integer probe readings for a mode schedule."""
    if not isinstance(schedule, (list, tuple)) or not schedule:
        raise InputError("A beat table needs at least one mode beat.")
    modes = [member(item, MODES, "Beat mode") for item in schedule]
    readings = {probe["name"]: probe["entry"] for probe in card["probes"]}
    rows = []
    for beat, mode in enumerate(modes, start=1):
        current = {}
        for probe in card["probes"]:
            value = step_temperature(readings[probe["name"]], probe["equilibrium"][mode], probe["ratio"][mode])
            current[probe["name"]] = value
            readings[probe["name"]] = value
        rows.append({"beat": beat, "mode": mode, "mode_name": card["modes"][mode]["name"], "temperatures": dict(current)})
    return rows


def feasible_prefix(card):
    """A plan is impossible up front when no mode equilibrium reaches liquidus."""
    for pad in card["pads"]:
        probe = next(item for item in card["probes"] if item["name"] == pad["probe"])
        if max(probe["equilibrium"].values()) < pad["liquidus"]:
            raise InputError(
                f"No single pass can bring {pad['name']} to its {pad['liquidus']}° liquidus: "
                "no mode equilibrium on the card reaches that temperature.")


def plan_pass(card, schedule):
    """Evaluate a complete schedule against every solder and attachment rule."""
    rows = simulate(card, schedule)
    pad_checks = []
    all_pads = True
    for pad in card["pads"]:
        series = [row["temperatures"][pad["probe"]] for row in rows]
        over = [row["beat"] for row in rows if row["temperatures"][pad["probe"]] > pad["peak"]]
        run = best = 0
        best_span = None
        start = None
        for beat, value in enumerate(series, start=1):
            if value >= pad["liquidus"]:
                if run == 0:
                    start = beat
                run += 1
                if run > best:
                    best, best_span = run, (start, beat)
            else:
                run = 0
        exit_temperature = series[-1]
        release_ok = exit_temperature <= pad["release"]
        liquidus_ok = best >= pad["liquidus_beats"]
        ok = not over and liquidus_ok and release_ok
        all_pads &= ok
        pad_checks.append({
            "name": pad["name"], "probe": pad["probe"], "peak_limit": pad["peak"],
            "liquidus": pad["liquidus"], "required_liquidus_beats": pad["liquidus_beats"],
            "release": pad["release"], "observed_peak": max(series),
            "longest_liquidus_beats": best,
            "liquidus_span": list(best_span) if best_span else None,
            "over_limit_beats": over, "exit_temperature": exit_temperature,
            "release_ok": release_ok, "liquidus_ok": liquidus_ok, "peak_ok": not over, "ok": ok,
        })
    attachment_checks = []
    for item in card["attachments"]:
        series = [row["temperatures"][item["probe"]] for row in rows]
        over = [beat for beat, value in enumerate(series, start=1) if value > item["limit"]]
        attachment_checks.append({
            "name": item["name"], "face": item["face"], "probe": item["probe"],
            "limit": item["limit"], "observed_peak": max(series), "over_limit_beats": over, "ok": not over,
        })
    closing = card["final_air_beats"]
    air_tail = all(row["mode"] == "air" for row in rows[-closing:]) if closing else True
    return {
        "ok": all_pads and air_tail,
        "pad_checks": pad_checks,
        "attachment_checks": attachment_checks,
        "air_tail_ok": air_tail,
        "beats": rows,
        "beat_count": len(rows),
    }


def _air_cooling(card, temps, beats_left, tail):
    """Deterministic forced-air cool-down; return a schedule suffix or None."""
    suffix = []
    current = dict(temps)
    for _ in range(beats_left):
        current = {
            probe["name"]: step_temperature(current[probe["name"]], probe["equilibrium"]["air"], probe["ratio"]["air"])
            for probe in card["probes"]
        }
        suffix.append("air")
        if all(current[pad["probe"]] <= pad["release"] for pad in card["pads"]):
            if len(suffix) >= tail:
                return suffix
            return ["air"] * tail if tail <= beats_left else None
    return None


def search_schedule(card, keep_attachments):
    """Exhaustive single-pass search: heat modes first, then a forced-air tail."""
    feasible_prefix(card)
    keep = set(keep_attachments)
    unknown = keep - {item["name"] for item in card["attachments"]}
    if unknown:
        raise InputError("Unknown attachment requested for the board type.")
    entries = tuple(sorted((probe["name"], probe["entry"]) for probe in card["probes"]))
    initial_runs = tuple(0 for _ in card["pads"])
    tail = card["final_air_beats"]
    heat_horizon = card["max_beats"] - tail
    best = None

    def violates(temps):
        if any(temps[pad["probe"]] > pad["peak"] for pad in card["pads"]):
            return True
        return any(temps[item["probe"]] > item["limit"]
                   for item in card["attachments"] if item["name"] in keep)

    def state_key(temps, runs):
        return (tuple(sorted(temps.items())), runs)

    # Iterative BFS keeps the shortest mode schedule that reaches each distinct
    # (temperatures, liquidus runs) state, so the search is complete within the horizon.
    frontier = [(dict(entries), initial_runs, [])]
    visited = {state_key(dict(entries), initial_runs)}
    while frontier:
        if len(visited) > MAX_SEARCH_STATES:
            raise InputError("The reachable thermal state space is too large to exhaust. "
                             "Reduce the beat horizon or the number of probes and positions.")
        next_frontier = []
        for temps, runs, schedule in frontier:
            depth = len(schedule)
            liquidus_done = all(run >= pad["liquidus_beats"] for pad, run in zip(card["pads"], runs, strict=True))
            if liquidus_done:
                suffix = _air_cooling(card, temps, card["max_beats"] - depth, tail)
                if suffix is not None and (best is None or len(schedule) + len(suffix) < len(best)):
                    best = schedule + suffix
                continue
            if depth >= heat_horizon:
                continue
            for mode in ("bottom", "top"):
                next_temps = {
                    probe["name"]: step_temperature(temps[probe["name"]], probe["equilibrium"][mode], probe["ratio"][mode])
                    for probe in card["probes"]
                }
                if violates(next_temps):
                    continue
                next_runs = tuple(
                    run + 1 if next_temps[pad["probe"]] >= pad["liquidus"] else 0
                    for pad, run in zip(card["pads"], runs, strict=True)
                )
                key = state_key(next_temps, next_runs)
                if key in visited:
                    continue
                visited.add(key)
                next_frontier.append((next_temps, next_runs, schedule + [mode]))
        frontier = next_frontier
    return best


def build_plans(card):
    """Offer the schedules that retain the most attachments on one board type."""
    attachment_names = [item["name"] for item in card["attachments"]]
    targets = [attachment_names] + [[name] for name in attachment_names] + [[]]
    proposals = []
    seen = set()
    for keep in targets:
        schedule = search_schedule(card, keep)
        if schedule is None:
            continue
        key = tuple(schedule)
        if key in seen:
            continue
        seen.add(key)
        check = plan_pass(card, schedule)
        retained = [item["name"] for item in check["attachment_checks"] if item["ok"]]
        proposals.append({
            "schedule": schedule,
            "beat_count": len(schedule),
            "retained_attachments": retained,
            "removed_attachments": [name for name in attachment_names if name not in retained],
            "check": check,
        })
    proposals.sort(key=lambda item: (-len(item["retained_attachments"]), item["beat_count"]))
    if not proposals:
        raise InputError(
            "No single continuous pass satisfies every solder position within the beat limit. "
            "Loosen a peak limit, extend the horizon or correct the work card calibration.")
    best = len(proposals[0]["retained_attachments"])
    return [item for item in proposals if len(item["retained_attachments"]) == best][:3]


def board_type_name(card, retained):
    suffix = " + ".join(retained) if retained else "bare board"
    return f"{card['title']} · {suffix}"


def _actual_matrix(payload, card):
    rows = payload.get("readings")
    if not isinstance(rows, list) or not rows:
        raise InputError("Record at least one beat of actual probe temperatures.")
    if len(rows) > MAX_BEATS:
        raise InputError(f"An oven record supports at most {MAX_BEATS} beats.")
    probe_names = [probe["name"] for probe in card["probes"]]
    matrix = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise InputError("Each recorded beat must be an object.")
        mode = member(row.get("mode"), MODES, f"Beat {index} mode")
        values = row.get("temperatures")
        if not isinstance(values, dict):
            raise InputError(f"Beat {index} needs a probe temperature object.")
        clean = {}
        for name in probe_names:
            if name not in values or values[name] is None:
                clean[name] = None
                continue
            clean[name] = _temperature(values[name], f"Beat {index} {name} actual temperature")
        matrix.append({"beat": index, "mode": mode, "temperatures": clean})
    return matrix


def verify_run(card, promised_attachments, payload):
    """Check an independent oven record; never interpolate an obscured reading."""
    matrix = _actual_matrix(payload, card)
    raw_entry = payload.get("entry") if isinstance(payload.get("entry"), dict) else {}
    entry_actual = {}
    for probe in card["probes"]:
        if probe["name"] not in raw_entry:
            continue
        if raw_entry[probe["name"]] is None:
            entry_actual[probe["name"]] = None
        else:
            entry_actual[probe["name"]] = _temperature(
                raw_entry[probe["name"]], f"{probe['name']} furnace-entry actual temperature")
    promised = set(promised_attachments)
    unknown = promised - {item["name"] for item in card["attachments"]}
    if unknown:
        raise InputError("The saved plan promises an attachment that is not on this work card.")
    pad_results = []
    any_failure = False
    any_pending = False
    for pad in card["pads"]:
        name = pad["probe"]
        series = [row["temperatures"][name] for row in matrix]
        if any(value is None for value in series):
            missing = [row["beat"] for row in matrix if row["temperatures"][name] is None]
            any_pending = True
            pad_results.append({
                "name": pad["name"], "probe": name, "status": "pending",
                "missing_beats": missing,
                "reason": f"Obscured readings at beats {', '.join(map(str, missing))}; supply them before judging this position.",
            })
            continue
        over = [row["beat"] for row in matrix if row["temperatures"][name] > pad["peak"]]
        run = best = 0
        span = None
        start = None
        for beat, value in enumerate(series, start=1):
            if value >= pad["liquidus"]:
                if run == 0:
                    start = beat
                run += 1
                if run > best:
                    best, span = run, (start, beat)
            else:
                run = 0
        liquidus_fail = best < pad["liquidus_beats"]
        release_fail = series[-1] > pad["release"]
        if over or liquidus_fail or release_fail:
            any_failure = True
            reasons = []
            if over:
                reasons.append(f"over peak {pad['peak']}° at beats {', '.join(map(str, over))}")
            if liquidus_fail:
                reasons.append(f"only {best} continuous liquidus beat(s), need {pad['liquidus_beats']}")
            if release_fail:
                reasons.append(f"exit temperature {series[-1]}° is above release {pad['release']}°")
            pad_results.append({
                "name": pad["name"], "probe": name, "status": "failed",
                "over_limit_beats": over, "longest_liquidus_beats": best,
                "liquidus_span": list(span) if span else None,
                "observed_peak": max(series), "exit_temperature": series[-1],
                "reason": "; ".join(reasons),
            })
        else:
            pad_results.append({
                "name": pad["name"], "probe": name, "status": "passed",
                "over_limit_beats": over, "longest_liquidus_beats": best,
                "liquidus_span": list(span) if span else None,
                "observed_peak": max(series), "exit_temperature": series[-1],
                "reason": f"Continuous liquidus run {span[0]}–{span[1]} and exit at {series[-1]}°.",
            })
    attachment_results = []
    for item in card["attachments"]:
        if item["name"] not in promised:
            attachment_results.append({"name": item["name"], "face": item["face"], "probe": item["probe"],
                                       "status": "not-promised", "reason": "Removed and built separately for this order."})
            continue
        name = item["probe"]
        series = [row["temperatures"][name] for row in matrix]
        if any(value is None for value in series):
            missing = [row["beat"] for row in matrix if row["temperatures"][name] is None]
            any_pending = True
            attachment_results.append({"name": item["name"], "face": item["face"], "probe": name, "status": "pending",
                                       "missing_beats": missing,
                                       "reason": f"Obscured readings at beats {', '.join(map(str, missing))}."})
            continue
        over = [beat for beat, value in enumerate(series, start=1) if value > item["limit"]]
        if over:
            any_failure = True
            attachment_results.append({"name": item["name"], "face": item["face"], "probe": name, "status": "failed",
                                       "over_limit_beats": over, "observed_peak": max(series),
                                       "reason": f"Exceeded {item['limit']}° limit at beats {', '.join(map(str, over))}."})
        else:
            attachment_results.append({"name": item["name"], "face": item["face"], "probe": name, "status": "passed",
                                       "over_limit_beats": over, "observed_peak": max(series),
                                       "reason": f"Whole run stayed at or below {item['limit']}°."})
    entry_checks = []
    for probe in card["probes"]:
        if probe["name"] not in entry_actual:
            entry_checks.append({"probe": probe["name"], "status": "not-recorded",
                                 "expected": probe["entry"],
                                 "reason": "No independent furnace-entry reading was supplied."})
            continue
        observed = entry_actual[probe["name"]]
        if observed is None:
            any_pending = True
            entry_checks.append({"probe": probe["name"], "status": "pending", "expected": probe["entry"],
                                 "reason": "The furnace-entry reading is obscured."})
        elif observed != probe["entry"]:
            any_failure = True
            entry_checks.append({"probe": probe["name"], "status": "failed", "recorded": observed,
                                 "expected": probe["entry"],
                                 "reason": f"Furnace entry {observed}° differs from card entry {probe['entry']}°."})
        else:
            entry_checks.append({"probe": probe["name"], "status": "passed", "recorded": observed,
                                 "expected": probe["entry"],
                                 "reason": "Entry actual temperature matches the original sheet."})
    planned_schedule = payload.get("schedule", [])
    if not isinstance(planned_schedule, list):
        planned_schedule = []
    mode_mismatch = []
    for index, row in enumerate(matrix):
        planned = planned_schedule[index] if index < len(planned_schedule) else None
        if planned not in MODES or row["mode"] != planned:
            mode_mismatch.append(row["beat"])
    if len(planned_schedule) > len(matrix):
        mode_mismatch.extend(range(len(matrix) + 1, len(planned_schedule) + 1))
    if any_failure:
        status = "failed"
    elif any_pending:
        status = "pending"
    else:
        status = "passed"
    return {
        "status": status,
        "promised_attachments": sorted(promised),
        "pad_results": pad_results,
        "attachment_results": attachment_results,
        "entry_checks": entry_checks,
        "entry_actual": entry_actual,
        "mode_mismatch_beats": mode_mismatch,
        "readings": matrix,
        "beat_count": len(matrix),
        "eligible": status == "passed",
    }


def public_plan(card, proposal):
    check = proposal["check"]
    return {
        "schedule": proposal["schedule"],
        "mode_names": [card["modes"][mode]["name"] for mode in proposal["schedule"]],
        "beat_count": proposal["beat_count"],
        "beat_seconds": card["beat_seconds"],
        "retained_attachments": proposal["retained_attachments"],
        "removed_attachments": proposal["removed_attachments"],
        "board_type": board_type_name(card, proposal["retained_attachments"]),
        "pad_checks": check["pad_checks"],
        "attachment_checks": check["attachment_checks"],
        "beats": check["beats"],
    }

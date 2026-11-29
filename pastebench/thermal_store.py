"""Persistence for reflow work cards, saved whole-pass plans and oven records."""

import json
from uuid import uuid4

from .reflow import board_type_name, parse_card, plan_pass, verify_run
from .store import MissingRecord, StaleRecord, json_text
from .values import InputError, integer, member, now_iso, text_value

CARD_LIMIT = 24
PLAN_LIMIT = 48
RUN_LIMIT = 64

THERMAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS thermal_card(
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspace(id),
  title TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
  card TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS thermal_cards_by_workspace ON thermal_card(workspace_id);
CREATE TABLE IF NOT EXISTS thermal_plan(
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspace(id),
  card_id TEXT NOT NULL REFERENCES thermal_card(id),
  card_snapshot TEXT NOT NULL, title TEXT NOT NULL,
  schedule TEXT NOT NULL, retained TEXT NOT NULL, board_type TEXT NOT NULL,
  aperture_result_id TEXT, transfer_result_id TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS thermal_plans_by_workspace ON thermal_plan(workspace_id);
CREATE TABLE IF NOT EXISTS thermal_run(
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspace(id),
  plan_id TEXT NOT NULL REFERENCES thermal_plan(id),
  title TEXT NOT NULL, readings TEXT NOT NULL, verdict TEXT NOT NULL,
  status TEXT NOT NULL, reviewer TEXT NOT NULL, note TEXT NOT NULL,
  created_at TEXT NOT NULL, reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS thermal_runs_by_workspace ON thermal_run(workspace_id);
"""


def install_thermal_schema(store):
    with store.transaction() as conn:
        conn.executescript(THERMAL_SCHEMA)


def _card_row(store, card_id):
    row = store.connect().execute("SELECT * FROM thermal_card WHERE id=?", (card_id,)).fetchone()
    if row is None:
        raise MissingRecord("This reflow work card no longer exists.")
    return row


def list_cards(store, workspace_id):
    store.find_workspace(workspace_id)
    rows = store.connect().execute(
        "SELECT c.*, (SELECT count(*) FROM thermal_plan p WHERE p.card_id=c.id) plan_count "
        "FROM thermal_card c WHERE c.workspace_id=? ORDER BY c.updated_at DESC,c.id",
        (workspace_id,),
    ).fetchall()
    return [dict(row, card=json.loads(row["card"])) for row in rows]


def create_card(store, workspace_id, payload):
    store.find_workspace(workspace_id)
    card = parse_card(payload)
    count = store.connect().execute(
        "SELECT count(*) FROM thermal_card WHERE workspace_id=?", (workspace_id,)
    ).fetchone()[0]
    if count >= CARD_LIMIT:
        raise InputError("This survey has reached its reflow card limit.")
    key, stamp = uuid4().hex, now_iso()
    with store.transaction() as conn:
        conn.execute(
            "INSERT INTO thermal_card VALUES (?,?,?,?,?,?,?)",
            (key, workspace_id, card["title"], 1, json_text(card), stamp, stamp),
        )
    return read_card(store, key)


def read_card(store, card_id):
    row = _card_row(store, card_id)
    plan_count = store.connect().execute(
        "SELECT count(*) FROM thermal_plan WHERE card_id=?", (card_id,)
    ).fetchone()[0]
    return {"id": row["id"], "workspace_id": row["workspace_id"], "title": row["title"],
            "revision": row["revision"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "plan_count": plan_count, "card": json.loads(row["card"])}


def update_card(store, card_id, payload):
    row = _card_row(store, card_id)
    expected = integer(payload.get("revision", row["revision"]), "Card revision", 1, 100000)
    card = parse_card(payload)
    stamp = now_iso()
    with store.transaction() as conn:
        cursor = conn.execute(
            "UPDATE thermal_card SET title=?,revision=revision+1,card=?,updated_at=? WHERE id=? AND revision=?",
            (card["title"], json_text(card), stamp, card_id, expected),
        )
        if not cursor.rowcount:
            raise StaleRecord("The work card changed after this editor opened. Reload it first.")
    return read_card(store, card_id)


def delete_card(store, card_id):
    _card_row(store, card_id)
    with store.transaction() as conn:
        conn.execute("DELETE FROM thermal_run WHERE plan_id IN (SELECT id FROM thermal_plan WHERE card_id=?)", (card_id,))
        conn.execute("DELETE FROM thermal_plan WHERE card_id=?", (card_id,))
        conn.execute("DELETE FROM thermal_card WHERE id=?", (card_id,))
    return {"deleted": card_id}


def list_plans(store, workspace_id):
    store.find_workspace(workspace_id)
    rows = store.connect().execute(
        "SELECT * FROM thermal_plan WHERE workspace_id=? ORDER BY created_at DESC,id", (workspace_id,)
    ).fetchall()
    items = []
    for row in rows:
        items.append(dict(row, schedule=json.loads(row["schedule"]), retained=json.loads(row["retained"]),
                          card_snapshot=json.loads(row["card_snapshot"])))
    return items


def _plan_row(store, plan_id):
    row = store.connect().execute("SELECT * FROM thermal_plan WHERE id=?", (plan_id,)).fetchone()
    if row is None:
        raise MissingRecord("This saved reflow plan no longer exists.")
    return row


def read_plan(store, plan_id):
    row = _plan_row(store, plan_id)
    return {"id": row["id"], "workspace_id": row["workspace_id"], "card_id": row["card_id"],
            "title": row["title"], "board_type": row["board_type"],
            "aperture_result_id": row["aperture_result_id"], "transfer_result_id": row["transfer_result_id"],
            "created_at": row["created_at"],
            "schedule": json.loads(row["schedule"]), "retained": json.loads(row["retained"]),
            "card_snapshot": json.loads(row["card_snapshot"])}


def save_plan(store, workspace_id, payload):
    store.find_workspace(workspace_id)
    card_id = payload.get("card_id")
    if not isinstance(card_id, str):
        raise InputError("Choose the work card this plan is built from.")
    row = _card_row(store, card_id)
    if row["workspace_id"] != workspace_id:
        raise MissingRecord("The work card belongs to a different survey.")
    card = json.loads(row["card"])
    schedule = payload.get("schedule")
    if not isinstance(schedule, list) or not schedule or any(item not in ("top", "bottom", "air") for item in schedule):
        raise InputError("Save a planned mode schedule using upper heat, lower heat or forced air beats.")
    check = plan_pass(card, schedule)
    if not check["ok"]:
        raise InputError("Only a schedule that satisfies every solder position can be saved.")
    retained = [item["name"] for item in check["attachment_checks"] if item["ok"]]
    count = store.connect().execute(
        "SELECT count(*) FROM thermal_plan WHERE workspace_id=?", (workspace_id,)
    ).fetchone()[0]
    if count >= PLAN_LIMIT:
        raise InputError("This survey has reached its saved reflow plan limit.")
    title = text_value(payload.get("title", ""), "Saved plan title", 110)
    aperture = payload.get("aperture_result_id")
    transfer = payload.get("transfer_result_id")
    for ref, label in ((aperture, "aperture ledger finding"), (transfer, "pad transfer finding")):
        if ref is not None and (not isinstance(ref, str) or len(ref) != 32):
            raise InputError(f"Choose a valid {label} reference.")
    if transfer is not None:
        linked = store.find_result(transfer)
        if linked.workspace_id != workspace_id:
            raise MissingRecord("The pad transfer finding belongs to a different survey.")
    if aperture is not None:
        linked = store.find_result(aperture)
        if linked.workspace_id != workspace_id:
            raise MissingRecord("The aperture ledger finding belongs to a different survey.")
    key = uuid4().hex
    with store.transaction() as conn:
        conn.execute(
            "INSERT INTO thermal_plan VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (key, workspace_id, card_id, json_text(card), title, json_text(schedule),
             json_text(retained), board_type_name(card, retained), aperture, transfer, now_iso()),
        )
    return read_plan(store, key)


def list_runs(store, workspace_id):
    store.find_workspace(workspace_id)
    rows = store.connect().execute(
        "SELECT * FROM thermal_run WHERE workspace_id=? ORDER BY created_at DESC,id", (workspace_id,)
    ).fetchall()
    return [dict(row, readings=json.loads(row["readings"]), verdict=json.loads(row["verdict"])) for row in rows]


def _run_row(store, run_id):
    row = store.connect().execute("SELECT * FROM thermal_run WHERE id=?", (run_id,)).fetchone()
    if row is None:
        raise MissingRecord("This independent oven record no longer exists.")
    return row


def read_run(store, run_id):
    row = _run_row(store, run_id)
    return {"id": row["id"], "workspace_id": row["workspace_id"], "plan_id": row["plan_id"],
            "title": row["title"], "status": row["status"], "reviewer": row["reviewer"],
            "note": row["note"], "created_at": row["created_at"], "reviewed_at": row["reviewed_at"],
            "readings": json.loads(row["readings"]), "verdict": json.loads(row["verdict"])}


def create_run(store, workspace_id, payload):
    store.find_workspace(workspace_id)
    plan = _plan_row(store, payload.get("plan_id", ""))
    if plan["workspace_id"] != workspace_id:
        raise MissingRecord("The saved plan belongs to a different survey.")
    card = json.loads(plan["card_snapshot"])
    schedule = json.loads(plan["schedule"])
    retained = json.loads(plan["retained"])
    verdict = verify_run(card, retained, {
        "readings": payload.get("readings"),
        "schedule": schedule,
        "entry": payload.get("entry") if isinstance(payload.get("entry"), dict) else {},
    })
    count = store.connect().execute(
        "SELECT count(*) FROM thermal_run WHERE workspace_id=?", (workspace_id,)
    ).fetchone()[0]
    if count >= RUN_LIMIT:
        raise InputError("This survey has reached its independent oven record limit.")
    title = text_value(payload.get("title", ""), "Oven record title", 110)
    key = uuid4().hex
    with store.transaction() as conn:
        conn.execute(
            "INSERT INTO thermal_run (id,workspace_id,plan_id,title,readings,verdict,status,reviewer,note,created_at,reviewed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (key, workspace_id, plan["id"], title, json_text(verdict["readings"]),
             json_text(verdict), verdict["status"], "", "", now_iso(), None),
        )
    return read_run(store, key)


def review_run(store, run_id, payload):
    row = _run_row(store, run_id)
    decision = member(payload.get("status"), ("verified", "retake", "note"), "Reflow review decision")
    reviewer = text_value(payload.get("reviewer", ""), "Inspector initials", 50)
    note = text_value(payload.get("note", ""), "Review note", 700, required=decision != "verified")
    if decision == "verified" and row["status"] != "passed":
        raise InputError("Only an oven record whose required evidence passed can be verified.")
    stamp = now_iso()
    final_status = row["status"] if decision == "note" else decision
    with store.transaction() as conn:
        conn.execute(
            "UPDATE thermal_run SET status=?,reviewer=?,note=?,reviewed_at=? WHERE id=?",
            (final_status, reviewer, note, stamp, run_id),
        )
    return read_run(store, run_id)

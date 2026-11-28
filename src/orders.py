"""Local operator records. Changes are serialized in SQLite."""
import sqlite3
from contextlib import closing
from pathlib import Path

STATES = ("inquiry", "scoped", "delivered", "accepted", "paid")


def ledger(db_path, ref):
    path = Path(db_path)
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        query = "SELECT ref,state,evidence,received_cents,at FROM events"
        if ref:
            return [dict(row) for row in conn.execute(query + " WHERE ref=? ORDER BY id", (ref,))]
        return [dict(row) for row in conn.execute(query + " ORDER BY id")]


def record(db_path, ref, state, evidence, received_cents=None):
    if not ref.strip() or not evidence.strip():
        raise ValueError("线索编号与依据不能为空")
    if state == "paid" and (received_cents is None or received_cents <= 0):
        raise ValueError("到账记录需要正整数人民币分与收款依据")
    if state != "paid" and received_cents is not None:
        raise ValueError("仅到账记录使用 --received-cents")
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, ref TEXT NOT NULL, state TEXT NOT NULL,
                evidence TEXT NOT NULL, received_cents INTEGER,
                at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(ref, state))""")
            prior = conn.execute("SELECT state,evidence,received_cents FROM events WHERE ref=? "
                                 "ORDER BY id DESC LIMIT 1", (ref,)).fetchone()
            if prior == (state, evidence, received_cents):
                return "已记录"
            step = STATES.index(prior[0]) + 1 if prior else 0
            if step >= len(STATES) or state != STATES[step]:
                raise ValueError("状态顺序为 " + " → ".join(STATES))
            conn.execute("INSERT INTO events(ref,state,evidence,received_cents) VALUES(?,?,?,?)",
                         (ref, state, evidence, received_cents))
            return state
    finally:
        conn.close()

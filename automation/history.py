"""Run history and audit log (SQLite, no server needed).

  runs        - one row per bot run with its headline numbers
  action_log  - every "Mark done" / "Undo" on a best action, with time
"""
import json
import sqlite3
from datetime import datetime


def _db(path):
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS runs(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, source TEXT, mode TEXT, seconds REAL,
        invoices INTEGER, matched INTEGER, payable INTEGER, actions INTEGER, at_stake REAL, kpis TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS action_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, action_key TEXT, title TEXT, done INTEGER, user TEXT)""")
    return con


def save_run(path, data, source):
    k = data["kpis"]
    with _db(path) as con:
        cur = con.execute(
            "INSERT INTO runs(ts,source,mode,seconds,invoices,matched,payable,actions,at_stake,kpis) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), source, data["mode"], data["seconds"], k["invoices"],
             k["matched"], k["payable"], len(data["actions"]), k["at_stake"], json.dumps(k)))
        return cur.lastrowid


def recent_runs(path, n=10):
    with _db(path) as con:
        cols = ["id", "ts", "source", "mode", "seconds", "invoices", "matched", "payable", "actions", "at_stake"]
        rows = con.execute(f"SELECT {','.join(cols)} FROM runs ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return [dict(zip(cols, r)) for r in rows]


def log_action(path, key, title, done, user="finance team"):
    with _db(path) as con:
        con.execute("INSERT INTO action_log(ts,action_key,title,done,user) VALUES(?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), key, title, int(bool(done)), user))


def done_keys(path):
    """Keys whose latest log entry is 'done'."""
    with _db(path) as con:
        rows = con.execute("""SELECT action_key, done FROM action_log WHERE id IN
                              (SELECT MAX(id) FROM action_log GROUP BY action_key)""").fetchall()
    return [k for k, d in rows if d]


def audit_log(path, n=20):
    with _db(path) as con:
        rows = con.execute("SELECT ts,title,done,user FROM action_log ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return [{"ts": t, "title": ti, "done": bool(d), "user": u} for t, ti, d, u in rows]

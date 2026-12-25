"""The permanent record: who asked, what happened, what it cost. Questions are saved with private data hidden."""
import json
import os
import sqlite3

db = sqlite3.connect(os.getenv("RECORD", "/data/leangate.db"), check_same_thread=False, isolation_level=None)
db.execute("CREATE TABLE IF NOT EXISTS record (id INTEGER PRIMARY KEY, time TEXT, app TEXT, status TEXT, "
           "tokens INTEGER, cost REAL, cached INTEGER, hidden INTEGER, info TEXT)")


def add(info):
    db.execute("INSERT INTO record (time, app, status, tokens, cost, cached, hidden, info) VALUES (?,?,?,?,?,?,?,?)",
               (info["time"], info["app"], info["status"], info["tokens"], info["cost"],
                info["status"] == "from cache", sum((info["hidden"] or {}).values()), json.dumps(info)))


def recent(count=50):
    return [json.loads(row[0]) for row in db.execute("SELECT info FROM record ORDER BY id DESC LIMIT ?", (count,))]


def usage():
    rows = db.execute("SELECT app, COUNT(*), SUM(status LIKE '%blocked'), SUM(cached), SUM(hidden), SUM(tokens), "
                      "SUM(cost) FROM record GROUP BY app")
    names = ("requests", "blocked", "cached", "hidden", "tokens", "cost")
    return {app: dict(zip(names, values)) for app, *values in rows}

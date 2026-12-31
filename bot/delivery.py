"""Sổ gửi chống trùng và API gửi tin riêng.
pending -> sending -> accepted | failed | unknown. Không bao giờ tự gửi lại sending/unknown."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://api.dingtalk.com/v1.0/"
MAX_ATTEMPTS = 3
COLUMNS = ("day", "kind", "recipient", "role", "state", "attempts", "receipt", "updated_at")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=30, isolation_level=None)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS deliveries(
            day TEXT NOT NULL, kind TEXT NOT NULL, recipient TEXT NOT NULL,
            role TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN('pending','sending','accepted','failed','unknown')),
            attempts INTEGER NOT NULL DEFAULT 0, receipt TEXT, updated_at TEXT NOT NULL,
            CHECK(state<>'accepted' OR length(receipt)>0),
            PRIMARY KEY(day,kind,recipient))""")

    def claim(self, day, kind, recipient, role):
        """True nếu tiến trình này được quyền gửi. Nguyên tử giữa nhiều tiến trình."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT OR IGNORE INTO deliveries VALUES(?,?,?,?,'pending',0,NULL,?)",
                            (day, kind, recipient, role, _now()))
            cur = self.db.execute(
                "UPDATE deliveries SET state='sending',attempts=attempts+1,updated_at=? "
                "WHERE day=? AND kind=? AND recipient=? AND state IN('pending','failed') "
                "AND attempts<?", (_now(), day, kind, recipient, MAX_ATTEMPTS))
            self.db.execute("COMMIT")
            return cur.rowcount == 1
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def finish(self, day, kind, recipient, state, receipt=None):
        cur = self.db.execute(
            "UPDATE deliveries SET state=?,receipt=?,updated_at=? "
            "WHERE day=? AND kind=? AND recipient=? AND state='sending'",
            (state, receipt, _now(), day, kind, recipient))
        if cur.rowcount != 1:
            raise RuntimeError("ledger_state_conflict")

    def states(self, day, kind):
        return {r: (role, s) for r, role, s in self.db.execute(
            "SELECT recipient,role,state FROM deliveries WHERE day=? AND kind=?", (day, kind))}

    def dump(self):
        return json.dumps([list(r) for r in self.db.execute(
            f"SELECT {','.join(COLUMNS)} FROM deliveries ORDER BY day,kind,recipient")])

    def restore(self, text):
        self.db.executemany("INSERT INTO deliveries VALUES(?,?,?,?,?,?,?,?)", json.loads(text))


def classify(status, body, target):
    if not isinstance(body, dict):
        body = {}
    receipt = body.get("processQueryKey")
    if 200 <= status < 300:
        # API trả 200 nhưng có thể loại riêng người nhận này.
        rejected = (body.get("invalidStaffIdList") or []) + (body.get("flowControlledStaffIdList") or [])
        if target in rejected:
            return "failed", None
        if isinstance(receipt, str) and receipt.strip():
            return "accepted", receipt
        return "unknown", None
    if 400 <= status < 500 and status != 408:
        return "failed", None
    return "unknown", None


class DingTalkSender:
    def __init__(self, client_id, secret, robot_code):
        self.client_id, self.secret, self.robot = client_id, secret, robot_code
        self.token = None

    def prepare(self):
        reply = requests.post(API + "oauth2/accessToken", timeout=(10, 20), json={
            "appKey": self.client_id, "appSecret": self.secret})
        reply.raise_for_status()
        self.token = reply.json().get("accessToken")
        if not self.token:
            raise RuntimeError("token_missing")

    def send(self, target, text):
        try:
            reply = requests.post(
                API + "robot/oToMessages/batchSend", timeout=(10, 25),
                headers={"x-acs-dingtalk-access-token": self.token},
                json={"robotCode": self.robot, "userIds": [target], "msgKey": "sampleText",
                      "msgParam": json.dumps({"content": text}, ensure_ascii=False)})
        except requests.RequestException:
            return "unknown", None      # có thể API đã nhận
        try:
            body = reply.json()
        except ValueError:
            body = None
        return classify(reply.status_code, body, target)

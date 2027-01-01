"""Chạy trên GitHub Actions.
  --snapshot      tính KPI từ Trainer Hub, cập nhật bản số liệu cho bot
  --dry-run       như trên nhưng chỉ tính, không ghi gì
  --send          đợi 08:00 rồi gửi báo cáo riêng, có sổ chống trùng
  --resend        gửi lại cho đúng một trainer (RESEND_NO = số thứ tự trong config.json), chỉ khi quản lý yêu cầu
  --init-ledger   tạo sổ gửi, chỉ dùng một lần
Repo công khai nên log chỉ in số đếm và mã lỗi, không in tên hay số KPI."""
import argparse
import json
import os
import sys
import time

import auth
import bao_cao
import delivery
import nguon
import settings
from git_store import StoreError, ledger_store, snapshot_store

KIND = "kpi_daily"
MAX_WAIT = 345 * 60          # GitHub chạy lịch trễ 2-8 tiếng nên đặt lịch từ tối hôm trước rồi đợi


class Refused(Exception):
    pass


def recipients(cfg):
    people = auth.active_principals(cfg)
    if cfg["environment"] == "test":
        allowed = set(cfg.get("allowed_test_staff_ids", []))
        people = [p for p in people if p.staff_id in allowed]
    return people


def off_hours(now):
    """Lượt theo lịch rơi vào buổi tối hoặc quá sớm để đợi: bỏ qua, lượt sau lo."""
    due = now.replace(hour=8, minute=0, second=0, microsecond=0)
    return now.hour >= 20 or (due - now).total_seconds() > MAX_WAIT


def wait_until_eight(clock=settings.now_vn, sleep=time.sleep):
    """Không gửi trước 08:00 Việt Nam. Kích hoạt sớm thì đợi, quá sớm thì dừng."""
    start = clock()
    due = start.replace(hour=8, minute=0, second=0, microsecond=0)
    if (due - start).total_seconds() > MAX_WAIT:
        raise Refused("too_early")
    while clock() < due:
        sleep(min(30, max(1, (due - clock()).total_seconds())))
    return clock()


def make_reports(cfg, people, snapshot, now):
    month = bao_cao.daily_month(snapshot, now)
    out = {}
    for p in people:
        text = (bao_cao.team_report(snapshot, month) if p.role == "leader"
                else bao_cao.trainer_report(snapshot, month, p.trainer_key))
        out[p.staff_id] = text
    return out


def summary(day, people, states, run_accepted):
    mine = [(p.role, states.get(p.staff_id, (None, "none"))[1]) for p in people]
    count = lambda state, role=None: sum(1 for r, s in mine if s == state and role in (None, r))
    return {
        "day": day, "accepted": run_accepted,
        "kpi_trainer_accepted": count("accepted", "trainer"),
        "kpi_leader_accepted": count("accepted", "leader"),
        "kpi_private_accepted": count("accepted"),
        "kpi_expected_private": len(people),
        "kpi_group_accepted": 0,
        "failed": count("failed"),
        "uncertain": count("unknown") + count("sending"),
        "outstanding": len(people) - count("accepted"),
    }


def complete(s):
    return (s["kpi_private_accepted"] == s["kpi_expected_private"] > 0
            and s["failed"] == s["uncertain"] == s["outstanding"] == 0)


def deliver(day, people, reports, ledger, sender, persist=lambda: None, kind=KIND):
    """Claim cả lượt -> lưu bền vững -> mới gọi API -> lưu kết quả."""
    states = ledger.states(day, kind)
    todo = [p for p in people if p.staff_id in reports
            and states.get(p.staff_id, (None, "pending"))[1] in ("pending", "failed")]
    if not todo:
        return 0
    sender.prepare()        # lỗi token xảy ra trước khi claim
    claimed = [p for p in todo if ledger.claim(day, kind, p.staff_id, p.role)]
    if not claimed:
        return 0
    persist()               # lỗi lưu tại đây: dừng, chưa gửi tin nào
    accepted = 0
    try:
        for person in claimed:
            state, receipt = sender.send(person.staff_id, reports[person.staff_id])
            ledger.finish(day, kind, person.staff_id, state, receipt)
            accepted += state == "accepted"
    finally:
        persist()
    return accepted


def show(value):
    print(json.dumps(value))


def send():
    cfg = settings.load_config()
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not cfg.get("schedule_enabled"):
        show({"skipped": "schedule_disabled", "messages_sent": 0})
        return 0
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and off_hours(settings.now_vn()):
        show({"skipped": "off_hours", "messages_sent": 0})
        return 0
    people = recipients(cfg)
    if not cfg.get("live_send_enabled"):
        raise Refused("live_send_disabled")
    if not people:
        raise Refused("no_recipients")
    now = wait_until_eight()
    day = now.date().isoformat()
    store = ledger_store()
    ledger = delivery.Ledger(":memory:")
    ledger.restore(store.load())
    result = summary(day, people, ledger.states(day, KIND), 0)
    if not complete(result):
        snapshot = nguon.read_hub(now)
        sender = delivery.DingTalkSender(*(settings.env("DINGTALK_" + n)
                                           for n in ("CLIENT_ID", "CLIENT_SECRET", "ROBOT_CODE")))
        sent = deliver(day, people, make_reports(cfg, people, snapshot, now), ledger, sender,
                       lambda: store.save(ledger.dump()))
        result = summary(day, people, ledger.states(day, KIND), sent)
    show(result)
    return 0 if complete(result) else 1


def pick_one(cfg, number):
    """Số thứ tự trainer trong config.json, để log công khai không lộ tên."""
    trainers = cfg.get("trainers", [])
    if not str(number).isdigit() or not 1 <= int(number) <= len(trainers):
        raise Refused("invalid_resend_number")
    person = auth.resolve(cfg, trainers[int(number) - 1]["staff_id"])
    if not person or person.role != "trainer" or person not in recipients(cfg):
        raise Refused("recipient_not_allowed")
    return person


def resend():
    cfg = settings.load_config()
    if not cfg.get("live_send_enabled"):
        raise Refused("live_send_disabled")
    people = [pick_one(cfg, os.environ.get("RESEND_NO", "").strip())]
    now = settings.now_vn()
    day = now.date().isoformat()
    kind = "kpi_resend:" + settings.env("GITHUB_RUN_ID")     # chạy lại cùng lượt không gửi trùng
    store = ledger_store()
    ledger = delivery.Ledger(":memory:")
    ledger.restore(store.load())
    sender = delivery.DingTalkSender(*(settings.env("DINGTALK_" + n)
                                       for n in ("CLIENT_ID", "CLIENT_SECRET", "ROBOT_CODE")))
    deliver(day, people, make_reports(cfg, people, nguon.read_hub(now), now), ledger, sender,
            lambda: store.save(ledger.dump()), kind)
    state = ledger.states(day, kind).get(people[0].staff_id, (None, "none"))[1]
    show({"day": day, "resend_state": state})
    return 0 if state == "accepted" else 1


def main(argv=None):
    settings.utf8_console()
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("snapshot", "dry-run", "send", "resend", "init-ledger"):
        mode.add_argument("--" + name, action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.send:
            return send()
        if args.resend:
            return resend()
        if args.init_ledger:
            store = ledger_store()
            if store.exists():
                raise Refused("ledger_already_exists")
            store.save("[]")
            show({"ledger_initialized": True})
            return 0
        snapshot = nguon.read_hub(settings.now_vn())
        if args.snapshot:
            snapshot_store().save(json.dumps(snapshot, ensure_ascii=False))
        extra = {}
        if args.dry_run:            # kiểm tra luôn bảng quyền và báo cáo từng người, chỉ in số đếm
            cfg, now = settings.load_config(), settings.now_vn()
            people = recipients(cfg)
            known = snapshot["months"][bao_cao.daily_month(snapshot, now)]["trainers"]
            extra = {"environment": cfg["environment"], "recipients": len(people),
                     "reports": len(make_reports(cfg, people, snapshot, now)),
                     "unmatched_trainers": sum(p.role == "trainer" and p.trainer_key not in known for p in people)}
        show({**extra, "saved": args.snapshot, "messages_sent": 0, "months": {
            m: {"trainers": len(d["trainers"]), "with_data": sum(t["k"] is not None for t in d["trainers"].values()),
                "sources": len(d["sources"])} for m, d in snapshot["months"].items()}})
        return 0
    except (Refused, settings.ConfigError, nguon.SourceError, StoreError) as error:
        show({"error": str(error)})
    except Exception as error:           # không in chi tiết có thể chứa dữ liệu riêng
        show({"error_type": type(error).__name__})
    return 2


if __name__ == "__main__":
    sys.exit(main())

import json, logging, os, subprocess, sys, threading
from datetime import datetime, timedelta
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DINGTALK_CLIENT_SECRET"] = "s" * 64
import app_stream, auth, bao_cao, delivery, git_store, hub_kpi, khoa, kpi_daily, nguon, settings

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=settings.TZ)
DAY = "2026-12-31"
A, B, C = "Nguyễn Văn An", "Trần Thị Đức", "Lê Quốc Đức"


def tables():
    kc = lambda n, a, r, na, nt, za, zt: dict(period="2026-12", snap_date="2026-12-31", trainer=n.upper(), area=a,
                                              avg_rate=r, new_actual=na, new_target=nt, zero_actual=za, zero_target=zt)
    ftf = dict(start="2026-12-17", end="2026-12-31", source_at="2026-12-31T03:00:00Z",
               modules=[dict(id="F2F", name="F2F", unit="shop", w={"MWG": 100},
                             ms=[dict(ch="MWG", date="2026-12-17", pct=0.1), dict(ch="MWG", date="2026-12-31", pct=1)])],
               rows=[dict(trainer=A, area="HA NOI", ch="MWG", d=3, t=10)])
    return dict(trainers=[dict(name=A, area="HA NOI"), dict(name=A.upper(), area="HA NOI"), dict(name=B, area="HA NOI"), dict(name=C, area="VINH")],
                pg_staff=[dict(code="1", trainer=A, area="HA NOI"), dict(code="2", trainer=B, area="HA NOI")],
                kpi_coaching=[kc(A, "HA NOI", 75, 1, 2, 11, 10), kc(B, "HA NOI", 100, 0, 0, 5, 5)],
                media_programs=[dict(campaign_type="noibo", program_id=1, program_name="Clip T12", start_date="2026-12-01T00:00:00+07:00", end_date="2026-12-31T00:00:00+07:00")],
                media_staff=[dict(campaign_type="noibo", program_id=1, employee_code=c, area="HA NOI", approved=n, target=1, updated_at="2026-12-31T02:00:00Z") for c, n in (("1", 1500), ("2", 5))],
                media_month=[dict(month="all", key="ftf", data=ftf), dict(month="2026-12", key="cfg", data=dict(programs={"noibo:1": dict(targetBy="trainer", targets=[dict(trainer=A, area="HA NOI", t=2000), dict(trainer=B, area="HA NOI", t=5)])}))])


def snap(now=NOW):
    return {"made_at": now.isoformat(timespec="seconds"), "months": {m: hub_kpi.build_month(tables(), m, now) for m in nguon.months(now)}}


@pytest.fixture
def cfg():
    c = json.loads((settings.BASE / "config.example.json").read_text("utf-8"))
    c.update(leader_staff_id="L", trainers=[
        {"staff_id": "A", "trainer_key": hub_kpi.norm(A), "active": True},
        {"staff_id": "B", "trainer_key": hub_kpi.norm(B), "active": True},
        {"staff_id": "C", "trainer_key": hub_kpi.norm(C), "active": True},
        {"staff_id": "X", "trainer_key": "x", "active": False}])
    settings.validate(c)
    return c


def ask(cfg, who, text, kind="1", now=NOW, data=None):
    return app_stream.reply_for(kind, who, text, lambda: cfg, now, lambda: data or snap(now))


def test_dm_id_group(cfg):
    assert "Các câu lệnh" in ask(cfg, "A", "chào bot") and ask(cfg, "A", "ID").endswith("A")
    for t in ("kpi", "id"):
        assert ask(cfg, "L", t, "2") == "Hãy nhắn riêng cho bot để dùng chức năng này."

def test_trainer_only_sees_self(cfg):
    own = ask(cfg, "A", "KPI của tôi")
    assert A.upper() in own and "ĐỨC" not in own and "ĐỘI" not in own
    for t in ("kpi hà nội", "kpi Trần Thị Đức", "kpi vinh", "kpi abc"):
        assert ask(cfg, "A", t) == app_stream.DENIED
    # xin cả đội cũng chỉ nhận phần của mình
    assert A.upper() in ask(cfg, "A", "kpi toàn đội") and "ĐỨC" not in ask(cfg, "A", "kpi tất cả")

def test_no_access(cfg):
    for who in ("X", "NOBODY", ""):
        assert "chưa được cấp quyền" in ask(cfg, who, "kpi")

def test_numbers(cfg):
    t = ask(cfg, "A", "kpi")
    assert "Nội bộ: 75%" in t and "Coaching PG mới: 1/2 PG · 50% → cần thêm 1" in t
    assert "Đối tác: 30%" in t and "3/10 shop · 30% → cần thêm 7" in t
    assert "Clip T12: 1.500/2.000 clip · 75% → cần thêm 500" in t and "Tổng: 60%" in t
    assert "Nội bộ 31/12" in t

def test_leader(cfg):
    t = ask(cfg, "L", "kpi")
    assert "TOÀN ĐỘI" in t and C.upper() + ": chưa có số" in t
    assert "VINH" not in ask(cfg, "L", "kpi hà nội") and A.upper() in ask(cfg, "L", "KPI An")
    assert "nhiều trainer trùng" in ask(cfg, "L", "kpi đức") and B.upper() in ask(cfg, "L", "kpi thị đức")
    assert "Không tìm thấy" in ask(cfg, "L", "kpi zzz")

def test_months(cfg):
    jan = datetime(2027, 1, 5, 9, 0, tzinfo=settings.TZ)
    assert "THÁNG 12/2026" in ask(cfg, "A", "kpi", now=jan)            # tháng 1 chưa có số
    assert "Chưa có số KPI" in ask(cfg, "A", "kpi tháng này 2027-01", now=jan)
    assert "THÁNG 12/2026" in ask(cfg, "A", "kpi tháng 12", now=jan) and "THÁNG 12/2026" in ask(cfg, "A", "kpi tháng trước", now=jan)
    assert "tháng này và tháng trước" in ask(cfg, "A", "kpi 2026-01")
    s = snap(jan)
    assert bao_cao.daily_month(s, jan.replace(day=1)) == "2026-12" and bao_cao.daily_month(s, jan) == "2027-01"

def test_stale_and_source_error(cfg):
    assert "hơn một ngày" in ask(cfg, "A", "kpi", data=snap(NOW - timedelta(days=2)))
    def broken(): raise nguon.SourceError("x")
    assert "Chưa tải được" in app_stream.reply_for("1", "A", "kpi", lambda: cfg, NOW, broken)

def test_supabase_error_and_paging(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "http://x"); monkeypatch.setenv("SUPABASE_SERVICE_KEY", "k")
    class R:
        def __init__(s, c, d): s.status_code, s.d = c, d
        def json(s): return s.d
    monkeypatch.setattr(nguon.requests, "get", lambda *a, params, **k: R(200, [1] * (1000 if params["offset"] < 2000 else 7)))
    assert len(nguon._get("t", "id")) == 2007
    for bad in (R(500, []), R(200, {"message": "x"})):
        monkeypatch.setattr(nguon.requests, "get", lambda *a, bad=bad, **k: bad)
        with pytest.raises(nguon.SourceError): nguon._get("t", "id")

def test_paged():
    text = "\n".join("dòng %d" % i for i in range(900))
    assert "Trang 1/" in app_stream.paged(text, 1) and "chỉ có" in app_stream.paged(text, 99)

def test_recipients_and_reports(cfg):
    assert kpi_daily.recipients(cfg) == []
    cfg["allowed_test_staff_ids"] = ["L"]
    assert [p.staff_id for p in kpi_daily.recipients(cfg)] == ["L"]
    cfg["environment"] = "production"
    people = kpi_daily.recipients(cfg)
    assert len(people) == 4
    r = kpi_daily.make_reports(cfg, people, snap(), NOW)
    assert "TOÀN ĐỘI" in r["L"] and B.upper() not in r["A"] and "Chưa có số" in r["C"]

def test_send_switches(cfg, monkeypatch, capsys):
    monkeypatch.setattr(settings, "load_config", lambda: cfg)
    assert kpi_daily.main(["--send"]) == 2 and "live_send_disabled" in capsys.readouterr().out
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    assert kpi_daily.main(["--send"]) == 0 and "schedule_disabled" in capsys.readouterr().out

def test_waits_until_eight():
    t = [NOW.replace(hour=7, minute=17)]
    end = kpi_daily.wait_until_eight(lambda: t[0], lambda s: t.__setitem__(0, t[0] + timedelta(seconds=s)))
    assert end >= NOW.replace(hour=8, minute=0)
    with pytest.raises(kpi_daily.Refused): kpi_daily.wait_until_eight(lambda: NOW.replace(hour=1))
    for hour, skip in ((0, True), (1, True), (3, False), (7, False), (9, False), (15, False), (20, True), (23, True)):
        assert kpi_daily.off_hours(NOW.replace(hour=hour)) is skip

# --- Gửi và sổ
class Fake:
    def __init__(self, plan=None): self.plan, self.calls = plan or {}, []
    def prepare(self): pass
    def send(self, target, text):
        self.calls.append(target)
        state = self.plan.get(target, "accepted")
        if state == "crash": raise KeyboardInterrupt
        return state, "r-" + target if state == "accepted" else None

def setup(cfg):
    people = auth.active_principals(cfg)
    return people, {p.staff_id: "x" for p in people}

def test_full_send_then_rerun(cfg, tmp_path):
    people, reports = setup(cfg); path = tmp_path / "l.db"; f = Fake()
    n = kpi_daily.deliver(DAY, people, reports, delivery.Ledger(path), f)
    led = delivery.Ledger(path)                         # khởi động lại
    s = kpi_daily.summary(DAY, people, led.states(DAY, "kpi_daily"), n)
    assert kpi_daily.complete(s) and s["kpi_trainer_accepted"] == 3 and s["kpi_leader_accepted"] == 1
    assert s["kpi_group_accepted"] == 0
    assert kpi_daily.deliver(DAY, people, reports, led, f) == 0 and len(f.calls) == 4

def test_unknown_kept_failed_retried(cfg):
    people, reports = setup(cfg); led = delivery.Ledger(":memory:")
    kpi_daily.deliver(DAY, people, reports, led, Fake({"A": "unknown", "B": "failed"}))
    s = kpi_daily.summary(DAY, people, led.states(DAY, "kpi_daily"), 0)
    assert (s["uncertain"], s["failed"], s["outstanding"]) == (1, 1, 2) and not kpi_daily.complete(s)
    again = Fake(); kpi_daily.deliver(DAY, people, reports, led, again)
    assert again.calls == ["B"]

def test_crash_after_claim(cfg, tmp_path):
    people, reports = setup(cfg); path = tmp_path / "l.db"
    with pytest.raises(KeyboardInterrupt):
        kpi_daily.deliver(DAY, people, reports, delivery.Ledger(path), Fake({"L": "crash"}))
    again = Fake(); kpi_daily.deliver(DAY, people, reports, delivery.Ledger(path), again)
    assert again.calls == []

def test_receipt_save_failure(cfg):
    people, reports = setup(cfg); led = delivery.Ledger(":memory:")
    led.finish = lambda *a: (_ for _ in ()).throw(OSError())
    with pytest.raises(OSError):
        kpi_daily.deliver(DAY, people, reports, led, Fake())
    assert set(s for _, s in led.states(DAY, "kpi_daily").values()) == {"sending"}

def test_persist_failure_sends_nothing(cfg):
    people, reports = setup(cfg); f = Fake()
    def broken(): raise git_store.StoreError("x")
    with pytest.raises(git_store.StoreError):
        kpi_daily.deliver(DAY, people, reports, delivery.Ledger(":memory:"), f, broken)
    assert f.calls == []

def test_concurrent_claim(tmp_path):
    path = tmp_path / "l.db"; delivery.Ledger(path); won = []
    def go(): won.append(delivery.Ledger(path).claim(DAY, "k", "A", "trainer"))
    ts = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert won.count(True) == 1 and len(won) == 8

def test_classify():
    c = delivery.classify
    assert c(200, {"processQueryKey": "k"}, "A") == ("accepted", "k")
    assert c(200, {"processQueryKey": "k", "invalidStaffIdList": ["A"]}, "A")[0] == "failed"
    assert c(200, {}, "A")[0] == c(500, {}, "A")[0] == c(408, {}, "A")[0] == c(200, None, "A")[0] == "unknown"
    assert c(403, {}, "A")[0] == "failed"

def test_sender_timeout_is_unknown(monkeypatch):
    def boom(*a, **k): raise delivery.requests.Timeout()
    monkeypatch.setattr(delivery.requests, "post", boom)
    assert delivery.DingTalkSender("a", "b", "c").send("A", "x") == ("unknown", None)

# --- Mã hóa và nhánh lưu trữ
def test_box():
    b = khoa.Box("config"); blob = b.seal("bí mật")
    assert b.open(blob) == "bí mật" and "bí mật".encode() not in blob
    for other in (khoa.Box("ledger"), khoa.Box("config", "k" * 64)):
        with pytest.raises(settings.ConfigError): other.open(blob)

def test_git_store(tmp_path):
    def git(*a, cwd=tmp_path): subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)
    git("init", "--bare", "remote")
    for n in ("one", "two"):
        git("init", n); git("remote", "add", "origin", str(tmp_path / "remote"), cwd=tmp_path / n)
    a, b = git_store.ledger_store(tmp_path / "one"), git_store.ledger_store(tmp_path / "two")
    with pytest.raises(git_store.StoreError, match="branch_missing"): a.load()
    a.save("[]"); a.load(); b.load()
    led = delivery.Ledger(":memory:"); led.claim(DAY, "k", "SECRET_ID", "trainer"); a.save(led.dump())
    with pytest.raises(git_store.StoreError, match="git_push_failed"): b.save("[]")
    new = delivery.Ledger(":memory:"); new.restore(b.load())
    assert new.states(DAY, "k")["SECRET_ID"][1] == "sending"
    s1, s2 = git_store.snapshot_store(tmp_path / "one"), git_store.snapshot_store(tmp_path / "two")
    s1.save("1"); s2.save("2"); assert s1.load() == "2"

def test_log_filter_strips_secrets():
    for msg, args, bad in (("reply text failed, error=https://hook?token=S", (), "token"), ("endpoint is %s", ({"ticket": "S"},), "ticket")):
        r = logging.LogRecord("sdk", 40, "", 0, msg, args, None)
        app_stream.SafeFilter().filter(r); assert bad not in r.getMessage()

def test_setup_env_helpers():
    import thiet_lap as t
    assert t.get(t.put("A=1", "B", "2"), "B") == "2"
    assert t.looks_like_secret("a" * 64) and not t.looks_like_secret("dingh7h6b2k7ztx97mch")

def test_dry_run_checks_mapping(cfg, monkeypatch, capsys):
    cfg["environment"] = "production"; cfg["trainers"][2]["trainer_key"] = "saiten"
    monkeypatch.setattr(settings, "load_config", lambda: cfg)
    monkeypatch.setattr(nguon, "read_hub", lambda now: snap())
    monkeypatch.setattr(settings, "now_vn", lambda: NOW)
    assert kpi_daily.main(["--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["recipients"], out["reports"], out["unmatched_trainers"], out["messages_sent"]) == (4, 4, 1, 0)

def test_auto_seal(cfg, tmp_path, monkeypatch):
    import dong_goi_quyen as d
    monkeypatch.setattr(settings, "BASE", tmp_path)
    src, enc = tmp_path / "config.json", tmp_path / "config.enc"
    src.write_text(json.dumps(cfg), "utf-8"); d.seal_if_changed()
    assert json.loads(khoa.Box("config").open(enc.read_bytes())) == cfg
    old = enc.read_bytes(); d.seal_if_changed(); assert enc.read_bytes() == old
    src.write_text("{}", "utf-8"); os.utime(src, (2e9, 2e9))
    with pytest.raises(settings.ConfigError): d.seal_if_changed()
    assert enc.read_bytes() == old

def test_leader_types_name_only(cfg):
    assert "nhiều trainer trùng" in ask(cfg, "L", "Đức") and B.upper() in ask(cfg, "L", "Trần Thị Đức")
    assert "KPI THÁNG 12/2026 · HA NOI" in ask(cfg, "L", "Hà Nội")
    for t in ("chào bot", "ok", "cảm ơn"):
        assert "Các câu lệnh" in ask(cfg, "L", t)
    # trainer gõ tên người khác thì không nhận số liệu
    assert "Các câu lệnh" in ask(cfg, "A", "Trần Thị Đức")


def test_resend_one_person_only(cfg, monkeypatch, capsys):
    cfg.update(environment="production", live_send_enabled=True)
    class Store:
        data = "[]"
        def load(self): return self.data
        def save(self, text): Store.data = text
    led = delivery.Ledger(":memory:"); people, reports = setup(cfg)
    kpi_daily.deliver(DAY, people, reports, led, Fake()); Store.data = led.dump()
    f = Fake()
    monkeypatch.setattr(settings, "load_config", lambda: cfg)
    monkeypatch.setattr(settings, "now_vn", lambda: NOW)
    monkeypatch.setattr(kpi_daily, "ledger_store", Store)
    monkeypatch.setattr(nguon, "read_hub", lambda now: snap(now))
    monkeypatch.setattr(delivery, "DingTalkSender", lambda *a: f)
    for n in ("CLIENT_ID", "CLIENT_SECRET", "ROBOT_CODE"): monkeypatch.setenv("DINGTALK_" + n, "s" * 64)
    monkeypatch.setenv("GITHUB_RUN_ID", "77"); monkeypatch.setenv("RESEND_NO", "2")
    assert kpi_daily.main(["--resend"]) == 0 and f.calls == ["B"]
    assert kpi_daily.main(["--resend"]) == 0 and f.calls == ["B"]     # chạy lại cùng lượt: không trùng
    assert "Trần" not in capsys.readouterr().out
    after = delivery.Ledger(":memory:"); after.restore(Store.data)
    assert len(after.states(DAY, "kpi_daily")) == 4                    # sổ hằng ngày giữ nguyên
    for bad in ("", "0", "4", "9", "x"):                               # 4 = trainer đã khóa
        monkeypatch.setenv("RESEND_NO", bad)
        assert kpi_daily.main(["--resend"]) == 2
    assert f.calls == ["B"]


def test_pull_permissions(cfg, tmp_path, monkeypatch):
    import dong_goi_quyen as d
    monkeypatch.setattr(settings, "BASE", tmp_path)
    class R:
        content = b""
        def raise_for_status(self): pass
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    def pull(): d._last = -10**9; d.pull_if_remote()
    R.content = khoa.Box("config").seal(json.dumps(cfg)); pull()
    assert settings.load_config()["leader_staff_id"] == "L"
    good = (tmp_path / "config.enc").read_bytes()
    R.content = b"hong"
    with pytest.raises(settings.ConfigError): pull()
    R.content = khoa.Box("config").seal('{"environment":"x"}')
    with pytest.raises(settings.ConfigError): pull()
    assert (tmp_path / "config.enc").read_bytes() == good      # bản lỗi không thay bản đang dùng
    (tmp_path / "config.json").write_text("{}")                # máy có config.json thì không tải
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: 1 / 0); pull()


def test_change_secret(cfg, tmp_path, monkeypatch, capsys):
    import doi_khoa, thiet_lap
    monkeypatch.setattr(settings, "BASE", tmp_path); monkeypatch.setattr(thiet_lap, "ENV", tmp_path / ".env")
    old, new = "o" * 64, "n" * 64
    monkeypatch.setenv("DINGTALK_CLIENT_SECRET", old)
    (tmp_path / ".env").write_text(f"DINGTALK_CLIENT_ID=c\nDINGTALK_CLIENT_SECRET={old}\nTEST_STAFF_ID=1\n")
    (tmp_path / "config.json").write_text(json.dumps(cfg))
    net = iter([False, None, True]); monkeypatch.setattr(doi_khoa, "accepted", lambda s: next(net))
    clip = iter(["linh tinh", old, old, new, new])
    assert doi_khoa.main(lambda: next(clip), lambda s: None) == 0
    env = (tmp_path / ".env").read_text()
    assert f"SECRET={new}" in env and old not in env and "TEST_STAFF_ID=1" in env
    assert json.loads(khoa.Box("config", new).open((tmp_path / "config.enc").read_bytes()))["leader_staff_id"] == "L"
    assert (tmp_path / "runtime/khoi_dong_lai.txt").exists()
    out = capsys.readouterr().out; assert new not in out and old not in out


def test_gan_tay_tren_hub():
    t = tables()
    t["media_month"].append(dict(month="all", key="tassign", data={"2": [dict(m="2026-12", t=A)], "1": [dict(m="2027-01", t=B)]}))
    conf = {}
    for r in t["media_month"]:
        conf.setdefault(r["month"], {})[r["key"]] = r["data"]
    ok = {x["n"]: x["ok"] for x in hub_kpi.media(t, conf, "2026-12", t["trainers"])[0]["T"]}
    assert ok[A] == 1505 and ok[B] == 0   # mã 2 chuyển sang A; mã 1 chưa đến tháng hiệu lực

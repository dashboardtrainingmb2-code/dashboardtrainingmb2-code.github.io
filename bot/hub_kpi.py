"""Chấm KPI giống trang Trainer Hub (hàm hScore, hDetail trong dashboard/index.html).
Đầu vào là các bảng Supabase; đầu ra chỉ gồm số tổng hợp theo trainer/khu vực, không có tên PG."""
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

GROUPS = ("Nội bộ", "Đối tác", "Truyền thông")
AREAS = ("HA NOI", "QUANG NINH", "THANH HOA", "VINH")
VN = timezone(timedelta(hours=7))


def _plain(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    return re.sub(r"[\u0300-\u036f]", "", s)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", re.sub("[đĐ]", "d", _plain(s)).lower())


def norm_area(s):
    return re.sub(r"[^a-zA-Z]", "", _plain(s)).upper()


def area_eq(a, n):
    if a in (None, ""):
        return False
    x = norm_area(a)
    return x == n or n in x or x in n


def num(v):
    try:
        v = float(v)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


def ymd(ts):
    if not ts:
        return ""
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return str(ts)[:10]
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(VN).strftime("%Y-%m-%d")


def _days(a, b):
    return (date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days


# ---------- Đối tác: FTF ----------
def ftf_std(module, ch, day):
    marks = sorted((x for x in module["ms"] if x["ch"] == ch), key=lambda x: x["date"])
    if not marks:
        return None
    if module["id"] == "SURVEY":
        return next((x for x in marks if x["date"] >= day), marks[-1])["pct"]
    if day <= marks[0]["date"]:
        return marks[0]["pct"]
    for a, b in zip(marks, marks[1:]):
        if day <= b["date"]:
            return a["pct"] + (b["pct"] - a["pct"]) * _days(day, a["date"]) / _days(b["date"], a["date"])
    return marks[-1]["pct"]


def ftf_mark(D, today):
    f2f = next(m for m in D["modules"] if m["id"] == "F2F")
    for d in sorted({x["date"] for x in f2f["ms"] if x.get("key") and x["date"] < D["end"]}):
        if d >= today:
            return d, f"Mốc {d[8:10]}/{d[5:7]}"
    return D["end"], "Cuối chiến dịch"


FTF_FIELDS = {"F2F": ("d", "t"), "SAMPLE": ("sa", "st"), "TEST2": ("wa", "wt")}


def ftf_cells(D, rows, today):
    day, _ = ftf_mark(D, today)
    out = []
    for ch in ("MWG", "OKA"):
        rs = [r for r in rows if r["ch"] == ch]
        for m in D["modules"] if rs else []:
            if not any(x["ch"] == ch for x in m["ms"]):
                continue
            fa, ft = FTF_FIELDS.get(m["id"], ("sv", "d2"))
            std = ftf_std(m, ch, day)
            pairs = [(num(r.get(fa)), num(r.get(ft))) for r in rs]
            out.append({"ch": ch, "name": m["name"], "unit": m.get("unit", ""), "std": std,
                        "w": num((m.get("w") or {}).get(ch)),
                        "a": sum(a for a, _ in pairs), "t": sum(t for _, t in pairs),
                        "need": sum(max(0, math.ceil(t * std - 1e-9) - a) for a, t in pairs)})
    return out


def ftf_score(cells):
    use = [c for c in cells if c["w"] > 0 and c["t"] > 0 and c["std"] > 0]
    total = sum(c["w"] for c in use)
    return sum(min(1, c["a"] / (c["t"] * c["std"])) * c["w"] for c in use) / total * 100 if total else None


# ---------- Truyền thông ----------
def media(tables, conf, month, trainers):
    names = {}
    for t in trainers:
        names.setdefault(norm(t["name"]), t["name"])

    def trainer(raw):
        if not raw:
            return "(Chưa gán trainer)"
        return names.get(norm(raw)) or str(raw).strip()

    C = conf.get(month, {})
    programs = (C.get("cfg") or {}).get("programs") or {}
    merged_trainer = {}
    for t in trainers:       # cùng tên ở hai khu vực thì không đoán
        k = norm(t["name"])
        merged_trainer[k] = None if k in merged_trainer else t["name"]
    people = {}
    for p in tables["pg_staff"]:
        name = merged_trainer.get(norm(p.get("trainer"))) or p.get("trainer")
        people[str(p["code"])] = {"trainer": name, "area": p.get("area")}
    for r in C.get("tmap") or []:
        people[str(r["code"])] = {**people.get(str(r["code"]), {}), **r}
    for code, hist in ((conf.get("all") or {}).get("tassign") or {}).items():   # gán tay trên Hub, hiệu lực từ tháng m
        hit = [x for x in hist if x["m"] <= month]
        if hit and hit[-1].get("t"):
            people[code] = {**people.get(code, {}), "ov": hit[-1]["t"]}
    first, last = month + "-01", month + "-31"
    out = []
    for p in tables["media_programs"]:
        cf = programs.get(f"{p['campaign_type']}:{p['program_id']}") or {}
        start = cf.get("from") or ymd(p.get("start_date"))
        end = cf.get("to") or ymd(p.get("end_date") or p.get("start_date"))
        if not start or start > last or end < first:
            continue
        staff = {}
        for x in tables["media_staff"]:
            if x["campaign_type"] == p["campaign_type"] and x["program_id"] == p["program_id"]:
                staff[str(x["employee_code"])] = x
        lead = next(iter(staff.values()), {})
        clips = cf.get("clips") or max(1, num(lead.get("target")) or 1)
        demo = C.get("demo") or {}
        if cf.get("scope") == "demo" and demo.get("pkey") == f"{p['campaign_type']}:{p['program_id']}":
            base = [(str(r["code"]), r) for r in demo.get("rows") or []]
        else:
            base = [(code, {}) for code in staff]
        rows = []
        for code, b in base:
            s, t = staff.get(code, {}), people.get(code, {})
            rows.append({"area": str(b.get("area") or s.get("area") or t.get("area") or "").upper(),
                         "trainer": trainer(t.get("ov") or b.get("trainer") or t.get("trainer")),
                         "ok": num(s.get("approved"))})
        by, targets = cf.get("targetBy"), cf.get("targets") or []
        A = {}
        for a in list(AREAS) + [r["area"] for r in rows]:
            if not a or a in A:
                continue
            l = [r for r in rows if r["area"] == a]
            hit = [x for x in targets if x.get("area") == a]
            if by == "area":
                t = num(hit[0].get("t")) if hit else None
            elif by == "trainer":
                t = sum(num(x.get("t")) for x in hit)
            else:
                t = None
            if a in AREAS and not l and not t:
                continue
            A[a] = {"t": len(l) * clips if t is None else t, "ok": sum(r["ok"] for r in l)}
        T = []
        if by == "trainer":
            pairs = list(dict.fromkeys((r["area"], r["trainer"]) for r in rows))
            for x in targets:
                n = trainer(x.get("trainer"))
                if all(n != q for _, q in pairs):
                    pairs.append((x.get("area"), n))
            for a, n in pairs:
                l = [r for r in rows if r["area"] == a and r["trainer"] == n]
                hit = next((x for x in targets if norm(x.get("trainer")) == norm(n)), None)
                t = hit.get("t") if hit else None
                T.append({"n": n, "t": len(l) * clips if t is None else num(t), "ok": sum(r["ok"] for r in l)})
        out.append({"name": p["program_name"], "start": start, "A": A, "T": T, "id": p["program_id"],
                    "upd": max((str(x.get("updated_at") or "") for x in staff.values()), default="")})
    return sorted(out, key=lambda x: (x["start"], x["id"]))


# ---------- Chấm điểm ----------
def score(tables, month, today, area=None, trainer=None, ctx=None):
    ctx = ctx or context(tables, month)
    in_area = lambda a: not area or area_eq(a, norm_area(area))
    is_tr = lambda n: not trainer or norm(n) == norm(trainer)
    items, g = [], dict.fromkeys(GROUPS)
    kc = [x for x in ctx["kc"] if in_area(x.get("area")) and is_tr(x.get("trainer"))]
    if kc:
        g["Nội bộ"] = sum(min(100, num(x.get("avg_rate"))) for x in kc) / len(kc)
        for label, a, t in (("Coaching PG mới", "new_actual", "new_target"),
                            ("Coaching PG 0–1★", "zero_actual", "zero_target")):
            target = sum(num(x.get(t)) for x in kc)
            if target:
                items.append({"g": "Nội bộ", "n": label, "u": "PG", "t": target,
                              "a": sum(num(x.get(a)) for x in kc),
                              "need": sum(max(0, num(x.get(t)) - num(x.get(a))) for x in kc)})
    D = ctx["ftf"]
    rows = [r for r in D["rows"] if in_area(r.get("area")) and is_tr(r.get("trainer"))] if D else []
    if rows:
        cells = ftf_cells(D, rows, today)
        g["Đối tác"] = ftf_score(cells)
        for c in cells:
            if c["t"]:
                items.append({"g": "Đối tác", "n": f"{c['ch']} · {c['name']}", "u": c["unit"],
                              "a": c["a"], "t": c["t"], "need": c["need"]})
    done = total = 0
    for m in ctx["media"]:
        cells = [x for x in m["T"] if is_tr(x["n"])] if trainer else [v for a, v in m["A"].items() if in_area(a)]
        t, ok = sum(x["t"] for x in cells), sum(x["ok"] for x in cells)
        if t > 0:
            done, total = done + min(ok, t), total + t
            items.append({"g": "Truyền thông", "n": m["name"], "u": "clip", "a": ok, "t": t, "need": max(0, t - ok)})
    if total:
        g["Truyền thông"] = done / total * 100
    have = [v for v in g.values() if v is not None]
    return {"g": g, "k": sum(have) / len(have) if have else None, "items": items}


def context(tables, month):
    conf = {}
    for r in tables["media_month"]:
        conf.setdefault(r["month"], {})[r["key"]] = r["data"]
    use = {}
    for p in tables["pg_staff"]:
        if p.get("trainer"):
            use[p["trainer"]] = use.get(p["trainer"], 0) + 1
    merged = {}
    for t in tables["trainers"]:
        k = (norm(t["name"]), norm_area(t["area"]))
        if k not in merged or use.get(t["name"], 0) > use.get(merged[k]["name"], 0):
            merged[k] = t
    hidden = set(((conf.get("all") or {}).get("org") or {}).get("hidden") or [])
    trainers = [t for t in merged.values() if norm(t["name"]) not in hidden]
    kc = [r for r in tables["kpi_coaching"] if r.get("period") == month]
    snap = max((r["snap_date"] for r in kc), default=None)
    D = (conf.get("all") or {}).get("ftf")
    if not (isinstance(D, dict) and isinstance(D.get("rows"), list) and isinstance(D.get("modules"), list)
            and (D.get("start") or "")[:7] <= month <= (D.get("end") or "9")[:7]):
        D = None
    return {"kc": [r for r in kc if r["snap_date"] == snap], "snap": snap, "ftf": D, "trainers": trainers,
            "media": media(tables, conf, month, trainers)}


def build_month(tables, month, now):
    """Bản số liệu một tháng: toàn đội, từng khu vực, từng trainer."""
    today = now.astimezone(VN).strftime("%Y-%m-%d")
    ctx = context(tables, month)
    sources = {}
    if ctx["snap"]:
        sources["Nội bộ"] = str(ctx["snap"])[:10]
    if ctx["ftf"]:
        sources["Đối tác"] = ymd(ctx["ftf"].get("source_at"))
    upd = max((m["upd"] for m in ctx["media"]), default="")
    if upd:
        sources["Truyền thông"] = ymd(upd)
    get = lambda **k: score(tables, month, today, ctx=ctx, **k)
    areas = sorted({t["area"] for t in ctx["trainers"]})
    return {"month": month, "sources": sources,
            "ftf_mark": ftf_mark(ctx["ftf"], today)[1] if ctx["ftf"] else "",
            "team": get(),
            "areas": {a: get(area=a) for a in areas},
            "trainers": {norm(t["name"]): {"name": t["name"].upper(), "area": t["area"], **get(trainer=t["name"])}
                         for t in ctx["trainers"]}}

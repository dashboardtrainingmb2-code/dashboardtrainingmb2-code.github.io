"""Đồng bộ F2F đối tác (Sheet MASTER DATA F2F) vùng MB2 -> Supabase mb2_media_month (month='all').

- key 'ftf': cấu hình chiến dịch (hạng mục, trọng số KPI, mốc) + số tổng theo trainer × khu vực × kênh.
- key 'ftf_shops': chi tiết từng shop (không có SĐT), dashboard chỉ tải khi mở màn cần dùng.
Chặn an toàn: thiếu cột, không có shop MB2, hoặc số shop < 50% lần trước -> dừng, giữ dữ liệu cũ.

Biến môi trường: GOOGLE_SA_JSON, SUPABASE_URL, SUPABASE_SERVICE_KEY, F2F_SHEET_ID
(ID Sheet để trong Secret vì Sheet mở cho mọi người có link, còn repo thì công khai.)
"""
import json, math, os, re, sys
from datetime import datetime, timezone

TAB, CFG_TAB, VUNG, SOURCE = "Data tổng hợp", "Bảng điều khiển", "MB2", "sheet-f2f"
COLS = {"id": "Store ID", "nm": "Tên shop", "vg": "Vùng", "kv": "Khu vực", "tr": "Trainer phụ trách", "ma": "Mã Trainer",
        "ch": "Kênh KPI", "ap": "F2F áp dụng", "st": "F2F Status", "pl": "Ngày Plan", "tg": "F2F Target Shop",
        "dn": "F2F Actual Shop", "hp": "HR dự kiến", "hc": "HR Check-in", "sx": "Tư vấn mẫu áp dụng",
        "sg": "Tư vấn mẫu Target HR", "sa": "Tư vấn mẫu Actual HR", "p1": "Test 1 Actual HR", "l1": "Test 1 tổng lượt làm",
        "m1": "Test 1 điểm TB", "wx": "Test 2 áp dụng", "wg": "Test 2 Target HR", "p2": "Test 2 Actual HR",
        "l2": "Test 2 tổng lượt làm", "m2": "Test 2 điểm TB", "sv": "HR khảo sát", "hl": "Điểm hài lòng", "up": "Cập nhật lúc"}
SHOP = ["id", "name", "ch", "area", "trainer", "status", "plan", "hc", "st", "sa", "wt", "wa", "sv", "l1", "m1", "l2", "m2", "hl"]


def num(x):
    try: return float(str(x).replace(",", ".") or 0)
    except ValueError: return 0.0


def tidy(v):
    return int(v) if isinstance(v, float) and v == int(v) else v


def pct(x):
    x = str(x).strip()
    return num(x.replace("%", "")) / (100 if "%" in x else 1)


def modules(cfg):
    """Đọc MODULE SETUP + MILESTONES để đổi cấu hình trên Sheet là dashboard đổi theo."""
    hi = next((i for i, r in enumerate(cfg) if r and r[0] == "Module ID" and "Tên hiển thị" in r), None)
    if hi is None: raise ValueError("Không đọc được MODULE SETUP trong Bảng điều khiển")
    h, out = cfg[hi], []
    for r in cfg[hi + 1:]:
        if not r or not str(r[0]).strip(): break
        g = lambda n: str(r[h.index(n)]).strip() if n in h and h.index(n) < len(r) else ""
        if g("Bật") != "TRUE" or r[0] not in ("F2F", "SAMPLE", "TEST2", "SURVEY"): continue
        kpi = g("KPI") == "TRUE"
        ms = [{"ch": m[1], "date": m[2], "pct": pct(m[3]), "key": m[4] if len(m) > 4 else ""}
              for m in cfg if len(m) > 3 and m[0] == r[0] and re.match(r"^\d{4}-\d\d-\d\d$", str(m[2]))]
        out.append({"id": r[0], "name": g("Tên hiển thị"), "unit": "shop" if g("Loại target") == "SHOP" else "HR", "ms": ms,
                    "w": {"MWG": num(g("KPI MWG (điểm)")) if kpi else 0, "OKA": num(g("KPI OKA (điểm)")) if kpi else 0}})
    if not any(m["id"] == "F2F" and m["ms"] for m in out): raise ValueError("Không đọc được mốc F2F trong Bảng điều khiển")
    return out


def build(data, cfg):
    hd = [str(h).strip() for h in data[0]] if data else []
    miss = [c for c in COLS.values() if c not in hd]
    if miss: raise ValueError("Sheet thiếu cột: " + ", ".join(miss))
    ix = {k: hd.index(c) for k, c in COLS.items()}
    agg, upd, shops = {}, "", []
    for r in data[1:]:
        g = lambda k: str(r[ix[k]]).strip() if ix[k] < len(r) else ""
        if g("vg") != VUNG or g("ap").upper() != "TRUE": continue
        upd = max(upd, g("up"))
        key = (g("kv"), g("tr") or "(Chưa gán)", g("ch") or "(Chưa rõ kênh)")
        a = agg.setdefault(key, dict.fromkeys(["t", "d", "t2", "d2", "late", "none", "st", "sa", "wt", "wa", "sv", "l1", "p1", "l2", "p2"], 0) | {"n": 0})
        sm, w5 = g("sx") == "TRUE", g("wx") == "TRUE"
        a["n"] += 1; a["t"] += num(g("tg")); a["d"] += num(g("dn")); a["t2"] += num(g("hp")); a["d2"] += num(g("hc"))
        a["late"] += g("st") == "Trễ"; a["none"] += g("st") == "Chưa có"
        if sm: a["st"] += num(g("sg")); a["sa"] += num(g("sa"))
        if w5: a["wt"] += num(g("wg")); a["wa"] += num(g("p2"))
        a["sv"] += num(g("sv")); a["l1"] += num(g("l1")); a["p1"] += num(g("p1")); a["l2"] += num(g("l2")); a["p2"] += num(g("p2"))
        nz = lambda k: tidy(num(g(k))) if g(k) else None
        shops.append([g("id"), g("nm"), key[2], key[0], key[1], g("st"), g("pl"), tidy(num(g("hc"))), nz("sg") if sm else None,
                      tidy(num(g("sa"))) if sm else None, nz("wg") if w5 else None, tidy(num(g("p2"))) if w5 else None,
                      tidy(num(g("sv"))), tidy(num(g("l1"))), nz("m1"), tidy(num(g("l2"))), nz("m2"), nz("hl")])
    kv = {str(r[0]).strip(): str(r[1]).strip() for r in cfg if len(r) > 1}
    for a in agg.values():  # target HR làm tròn lên theo trainer × kênh (ROUNDING_LEVEL của Sheet)
        a["st"] = math.ceil(a["st"] - 1e-9); a["wt"] = math.ceil(a["wt"] - 1e-9)
    rows = [{"area": k[0], "trainer": k[1], "ch": k[2], **{x: tidy(v) for x, v in a.items()}} for k, a in sorted(agg.items())]
    mods = modules(cfg)
    return {"name": kv.get("CAMPAIGN_NAME", ""), "start": kv.get("START_DATE", ""), "end": kv.get("END_DATE", ""), "source_at": upd,
            "shops": len(shops), "milestones": next(m["ms"] for m in mods if m["id"] == "F2F"), "modules": mods, "rows": rows,
            }, {"source_at": upd, "cols": SHOP, "rows": shops}


def main():
    import requests
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    base = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/"
    key = os.environ["SUPABASE_SERVICE_KEY"]
    H = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    def log(ok, n, msg):
        requests.post(base + "mb2_sync_log", headers=H, json={"source": SOURCE, "ok": ok, "rows": n, "message": msg[:500]}, timeout=30)
        print(("OK " if ok else "LỖI ") + msg)
    try:
        cr = service_account.Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_SA_JSON"]),
            scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
        cr.refresh(Request())

        def get(tab):
            r = requests.get(f"https://sheets.googleapis.com/v4/spreadsheets/{os.environ['F2F_SHEET_ID'].strip()}/values/{requests.utils.quote(tab)}",
                             headers={"Authorization": f"Bearer {cr.token}"}, timeout=90)
            if r.status_code >= 300: raise ValueError(f"Không đọc được tab {tab}: HTTP {r.status_code}")
            return r.json().get("values", [])
        out, det = build(get(TAB), get(CFG_TAB))
        q = requests.get(base + "mb2_media_month", headers=H, params={"month": "eq.all", "key": "eq.ftf", "select": "data"}, timeout=30)
        q.raise_for_status()
        old = q.json()[0]["data"] if q.json() else {}
        if not out["shops"]: raise ValueError("Không có shop MB2 nào trong Sheet")
        if old.get("name") == out["name"] and out["shops"] < 0.5 * old.get("shops", 0):
            raise ValueError(f"Dừng: chỉ còn {out['shops']} shop, lần trước {old['shops']}")
        r = requests.post(base + "mb2_media_month?on_conflict=month,key", timeout=60,
                          headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"},
                          json=[{"month": "all", "key": k, "data": d, "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": SOURCE}
                                for k, d in (("ftf", out), ("ftf_shops", det))])
        if r.status_code >= 300: raise ValueError(f"Lỗi ghi Supabase: {r.status_code} {r.text}")
        log(True, out["shops"], f"{sum(x['d'] for x in out['rows'])}/{sum(x['t'] for x in out['rows'])} shop Done · nguồn {out['source_at']}")
    except Exception as e:
        msg = str(e).replace(os.environ.get("F2F_SHEET_ID", "").strip() or "\0", "***")
        log(False, 0, msg); sys.exit(1)


if __name__ == "__main__":
    main()

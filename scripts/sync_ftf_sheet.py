"""Đồng bộ F2F đối tác (Sheet MASTER DATA F2F) vùng MB2 -> Supabase mb2_media_month (month='all', key='ftf').

Chỉ lưu số tổng theo trainer × khu vực × kênh, không lưu từng shop hay SĐT.
Chặn an toàn: thiếu cột, không có shop MB2, hoặc số shop < 50% lần trước -> dừng, giữ dữ liệu cũ.

Biến môi trường: GOOGLE_SA_JSON, SUPABASE_URL, SUPABASE_SERVICE_KEY, F2F_SHEET_ID
(ID Sheet để trong Secret vì Sheet mở cho mọi người có link, còn repo thì công khai.)
"""
import json, os, re, sys
from datetime import datetime, timezone

TAB, CFG_TAB, VUNG, SOURCE = "Data tổng hợp", "Bảng điều khiển", "MB2", "sheet-f2f"
COLS = {"kv": "Khu vực", "tr": "Trainer phụ trách", "ma": "Mã Trainer", "ch": "Kênh KPI", "st": "F2F Status",
        "tg": "F2F Target Shop", "dn": "F2F Actual Shop", "hp": "HR dự kiến", "hc": "HR Check-in",
        "ap": "F2F áp dụng", "vg": "Vùng", "up": "Cập nhật lúc"}


def num(x):
    try: return float(str(x).replace(",", ".") or 0)
    except ValueError: return 0.0


def build(data, cfg):
    hd = [str(h).strip() for h in data[0]] if data else []
    miss = [c for c in COLS.values() if c not in hd]
    if miss: raise ValueError("Sheet thiếu cột: " + ", ".join(miss))
    ix = {k: hd.index(c) for k, c in COLS.items()}
    agg, upd, shops = {}, "", 0
    for r in data[1:]:
        g = lambda k: str(r[ix[k]]).strip() if ix[k] < len(r) else ""
        if g("vg") != VUNG or g("ap").upper() != "TRUE": continue
        shops += 1; upd = max(upd, g("up"))
        a = agg.setdefault((g("kv"), g("tr") or "(Chưa gán)", g("ch") or "(Chưa rõ kênh)"),
                           {"code": g("ma"), "t": 0, "d": 0, "t2": 0, "d2": 0, "late": 0, "none": 0})
        a["t"] += num(g("tg")); a["d"] += num(g("dn")); a["t2"] += num(g("hp")); a["d2"] += num(g("hc"))
        a["late"] += g("st") == "Trễ"; a["none"] += g("st") == "Chưa có"
    kv = {str(r[0]).strip(): str(r[1]).strip() for r in cfg if len(r) > 1}
    ms = [{"ch": r[1], "date": r[2], "pct": num(r[3].replace("%", "")) / (100 if "%" in r[3] else 1)}
          for r in cfg if len(r) > 3 and r[0] == "F2F" and re.match(r"^\d{4}-\d\d-\d\d$", str(r[2]))]
    if not ms: raise ValueError("Không đọc được mốc F2F trong Bảng điều khiển")
    rows = [{"area": k[0], "trainer": k[1], "ch": k[2], **{x: (int(v) if isinstance(v, float) and v == int(v) else v) for x, v in a.items()}}
            for k, a in sorted(agg.items())]
    return {"name": kv.get("CAMPAIGN_NAME", ""), "start": kv.get("START_DATE", ""), "end": kv.get("END_DATE", ""),
            "source_at": upd, "shops": shops, "milestones": ms, "rows": rows}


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
        out = build(get(TAB), get(CFG_TAB))
        q = requests.get(base + "mb2_media_month", headers=H, params={"month": "eq.all", "key": "eq.ftf", "select": "data"}, timeout=30)
        q.raise_for_status()
        old = q.json()[0]["data"] if q.json() else {}
        if not out["shops"]: raise ValueError("Không có shop MB2 nào trong Sheet")
        if old.get("name") == out["name"] and out["shops"] < 0.5 * old.get("shops", 0):
            raise ValueError(f"Dừng: chỉ còn {out['shops']} shop, lần trước {old['shops']}")
        r = requests.post(base + "mb2_media_month?on_conflict=month,key", timeout=60,
                          headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"},
                          json={"month": "all", "key": "ftf", "data": out, "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": SOURCE})
        if r.status_code >= 300: raise ValueError(f"Lỗi ghi Supabase: {r.status_code} {r.text}")
        log(True, out["shops"], f"{sum(x['d'] for x in out['rows'])}/{sum(x['t'] for x in out['rows'])} shop Done · nguồn {out['source_at']}")
    except Exception as e:
        msg = str(e).replace(os.environ.get("F2F_SHEET_ID", "").strip() or "\0", "***")
        log(False, 0, msg); sys.exit(1)


if __name__ == "__main__":
    main()

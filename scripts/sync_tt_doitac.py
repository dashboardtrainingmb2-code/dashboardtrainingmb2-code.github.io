"""Đồng bộ Truyền thông đối tác vùng MB2 từ otraining -> Supabase mb2_media_month (month='all').

- key 'ttdt': chương trình, target theo khu vực, số tổng theo khu vực × trainer × kênh.
- key 'ttdt_ct': người đã nộp bài và từng shop, Hub chỉ tải khi mở mục Đối tác.
otraining không trả về trainer nên trainer lấy theo tên shop ở tab DANH SACH GÁN SHOP (Sheet nhân sự MB2).
Cách tính giống otraining: người có >= 1 clip được duyệt = 1 người đạt.
Chặn an toàn: nguồn lỗi, không có nhân sự, hoặc số nhân sự < 50% lần trước -> dừng, giữ dữ liệu cũ.

Biến môi trường: GOOGLE_SA_JSON, SUPABASE_URL, SUPABASE_SERVICE_KEY
"""
import json, os, re, sys
from datetime import datetime, timedelta, timezone

API, SOURCE, KEEP_DAYS = "https://otraining.io.vn/api/partner-tt", "otraining-ttdt", 100
SHEET_ID = os.environ.get("SHEET_ID") or "1rn4T5iMIurpVNwWd2Z2zwdwc1pVndLTR83ELXkwearQ"
TAB, NO_TR, NO_SHOP = "DANH SACH GÁN SHOP", "(Chưa gán trainer)", "(Chưa rõ shop)"


def clean(s): return re.sub(r"\s+", " ", str(s or "")).strip()


def num(x):
    try: return int(float(x or 0))
    except ValueError: return 0


def vn_date(s):  # nguồn lưu 0h giờ VN dưới dạng UTC
    return (datetime.fromisoformat(s.replace("Z", "+00:00")) + timedelta(hours=7)).strftime("%Y-%m-%d") if s else ""


def shop_trainers(rows):
    """{tên shop: trainer}. Shop có từ 2 trainer trở lên thì không đoán."""
    h = [clean(x) for x in rows[0]] if rows else []
    miss = [c for c in ("Staff Name", "Shop", "Loại gán shop") if c not in h]
    if miss: raise ValueError("Tab gán shop thiếu cột: " + ", ".join(miss))
    n, s, k = h.index("Staff Name"), h.index("Shop"), h.index("Loại gán shop")
    m = {}
    for r in rows[1:]:
        if len(r) > max(n, s, k) and clean(r[k]) == "Trainer": m.setdefault(clean(r[s]).lower(), set()).add(clean(r[n]))
    return {a: next(iter(b)) for a, b in m.items() if len(b) == 1}


def channel(ch, shop):
    ch = clean(ch).upper()
    if ch != "MWG": return ch or "KHÁC"
    part = shop.split(" - ")
    return "ĐMX" if len(part) > 2 and part[2].startswith("ĐM") else "TGDĐ"


def build(prog, emps, regions, tr):
    """Trả về (số tổng, chi tiết) của một chương trình."""
    agg, shops, staff = {}, {}, []
    for e in emps:
        p = next((x for x in e.get("programs") or [] if x.get("program_id") == prog["id"]), None)
        if p is None: continue
        shop, area = clean(e.get("store_name")) or NO_SHOP, clean(e.get("area")).upper()
        t, ch = tr.get(shop.lower(), NO_TR), channel(e.get("channel"), shop)
        sub, ok = num(p.get("submitted")), num(p.get("approved"))
        links = [l for l in p.get("links") or [] if isinstance(l, dict)]
        views = sum(num(l.get("view_count")) for l in links)
        a = agg.setdefault((area, t, ch), dict.fromkeys(("n", "co", "dat", "sub", "ok", "views"), 0))
        s = shops.setdefault((shop, area), [shop, area, ch, t, 0, 0, 0])
        a["n"] += 1; a["co"] += sub > 0; a["dat"] += ok > 0; a["sub"] += sub; a["ok"] += ok; a["views"] += views
        s[4] += 1; s[5] += sub > 0; s[6] += ok > 0
        if sub:
            staff.append([clean(e.get("full_name")), clean(e.get("employee_code")), area, ch, shop, t, sub, ok, views,
                          [[l.get("url"), l.get("status")] for l in links if str(l.get("url")).startswith("http")][:3]])
    light = {**prog, "areas": [{"a": clean(r.get("label")).upper(), "t": num(r.get("target")), "n": num(r.get("total_staff"))} for r in regions],
             "rows": [{"area": k[0], "trainer": k[1], "ch": k[2], **v} for k, v in sorted(agg.items())]}
    return light, {"staff": staff, "shops": [v for _, v in sorted(shops.items())]}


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

    def get(path, **p):
        r = requests.get(f"{API}/{path}", params=p, timeout=120)
        if r.status_code != 200: raise ValueError(f"otraining {path}: HTTP {r.status_code}")
        v = r.json()
        if not isinstance(v, dict) or not v.get("success"): raise ValueError(f"otraining {path}: dữ liệu lạ")
        return v
    try:
        cr = service_account.Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_SA_JSON"]),
            scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
        cr.refresh(Request())
        r = requests.get(f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values/{requests.utils.quote(TAB)}!A:P",
                         headers={"Authorization": f"Bearer {cr.token}"}, timeout=90)
        if r.status_code >= 300: raise ValueError(f"Không đọc được tab {TAB}: HTTP {r.status_code}")
        tr = shop_trainers(r.json().get("values", []))
        oldest = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
        progs = [{"id": p["id"], "cid": c["id"], "name": clean(p["name"]), "camp": clean(c["name"]), "pf": clean(p.get("platform")),
                  "from": vn_date(p.get("start_date")), "to": vn_date(p.get("end_date"))}
                 for c in get("campaigns")["campaigns"] for p in c.get("programs") or [] if p.get("start_date") and p.get("end_date")]
        progs = [p for p in progs if p["to"] >= oldest]
        if not progs: raise ValueError("Không có chương trình đối tác nào gần đây")
        q = requests.get(base + "mb2_media_month", headers=H, params={"month": "eq.all", "key": "eq.ttdt", "select": "data"}, timeout=30)
        q.raise_for_status()
        old = {p["id"]: sum(x["n"] for x in p["rows"]) for p in (q.json()[0]["data"]["progs"] if q.json() else [])}
        out, det = [], {}
        for p in progs:
            f = dict(campaignId=p["cid"], programId=p["id"], vung="MB2", area="all")
            e = get("employees", **f, search="", page=1, limit=50000)
            if len(e["employees"]) < num(e.get("total")): raise ValueError(f"{p['name']}: chỉ đọc được {len(e['employees'])}/{e.get('total')} nhân sự")
            a, d = build(p, e["employees"], get("region-breakdown", **f)["breakdown"], tr)
            n = sum(x["n"] for x in a["rows"])
            if not n or n < 0.5 * old.get(p["id"], 0): raise ValueError(f"Dừng: {p['name']} chỉ còn {n} nhân sự, lần trước {old.get(p['id'], 0)}")
            out.append(a); det[str(p["id"])] = d
        now = datetime.now(timezone.utc).isoformat()
        src = get("last-update").get("last_update") or now
        r = requests.post(base + "mb2_media_month?on_conflict=month,key", timeout=120,
                          headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"},
                          json=[{"month": "all", "key": k, "data": v, "updated_at": now, "updated_by": SOURCE}
                                for k, v in (("ttdt_ct", {"at": now, "progs": det}), ("ttdt", {"at": now, "src_at": src, "progs": out}))])
        if r.status_code >= 300: raise ValueError(f"Lỗi ghi Supabase: {r.status_code} {r.text}")
        rows = [x for p in out for x in p["rows"]]
        n = sum(x["n"] for x in rows)
        log(True, n, " · ".join(f"{p['name']}: {sum(x['dat'] for x in p['rows'])}/{sum(x['t'] for x in p['areas'])} người đạt" for p in out)
            + f" · có trainer {round(100 * sum(x['n'] for x in rows if x['trainer'] != NO_TR) / n)}%")
    except Exception as e:
        log(False, 0, str(e)); sys.exit(1)


if __name__ == "__main__":
    main()

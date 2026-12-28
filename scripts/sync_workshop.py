"""Đồng bộ Workshop đối tác vùng MB2 từ otraining -> Supabase mb2_media_month (month='all', key='ws').

Tự lấy các chiến dịch mới nhất, chiến dịch nào có lớp workshop MB2 thì ghi.
Chặn an toàn: nguồn lỗi, không có lớp nào, hoặc một chiến dịch tụt dưới 50% số lớp -> dừng, giữ dữ liệu cũ.
Không lấy ảnh lớp học và thông tin người tham dự.

Biến môi trường: SUPABASE_URL, SUPABASE_SERVICE_KEY
"""
import json, os, re, sys
from datetime import datetime, timedelta, timezone

API, SOURCE, LATEST = "https://otraining.io.vn/api", "otraining-ws", 6
Q = {"userArea": "MB2", "userType": "Leader", "vungFilter": "MB2"}
AREA = {"HANOI": "HÀ NỘI", "QUANGNINH": "QUẢNG NINH", "THANHHOA": "THANH HÓA", "VINH": "VINH"}


def clean(s): return re.sub(r"\s+", " ", str(s or "")).strip()


def arr(s):
    try: v = json.loads(s) if isinstance(s, str) else s
    except ValueError: v = [s]
    return [clean(x) for x in v or [] if clean(x)]


def vn_date(s):  # nguồn lưu 0h giờ VN dưới dạng UTC
    if not s: return ""
    return (datetime.fromisoformat(s.replace("Z", "+00:00")) + timedelta(hours=7)).strftime("%Y-%m-%d")


def build(ws, charts):
    sv = {clean(c.get("label")): c for c in charts}
    out = []
    for w in ws:
        if "MB2" not in arr(w.get("oppo_vung")): continue
        n = clean(w.get("class_name")); c = sv.get(n, {}); k = int(c.get("score_sample_count") or 0)
        out.append({"id": w["id"], "name": n, "areas": [AREA.get(a.upper().replace(" ", ""), a) for a in arr(w.get("oppo_areas"))],
                    "ch": sorted(arr(w.get("channels"))), "date": vn_date(w.get("training_date")), "time": str(w.get("start_time") or "")[:5],
                    "place": clean(w.get("location_name")), "status": clean(w.get("status")), "t": int(w.get("target_students") or 0),
                    "a": int(w.get("actual_quantity") or 0), "sv": int(c.get("total_survey_count") or 0),
                    "score": round(float(c.get("total_score_sum") or 0) / k, 2) if k else None})
    return sorted(out, key=lambda x: (x["date"], x["time"]))


def main():
    import requests
    base = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/"
    key = os.environ["SUPABASE_SERVICE_KEY"]
    H = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    def log(ok, n, msg):
        requests.post(base + "mb2_sync_log", headers=H, json={"source": SOURCE, "ok": ok, "rows": n, "message": msg[:500]}, timeout=30)
        print(("OK " if ok else "LỖI ") + msg)

    def get(path, **p):
        r = requests.get(API + path, params=p, timeout=60)
        if r.status_code != 200: raise ValueError(f"otraining {path}: HTTP {r.status_code}")
        v = r.json()
        if not isinstance(v, list): raise ValueError(f"otraining {path}: dữ liệu lạ")
        return v
    try:
        camps = []
        for c in sorted(get("/campaigns"), key=lambda x: -x["id"])[:LATEST]:
            ws = get(f"/campaigns/{c['id']}/workshops", campaignId=c["id"], **Q)
            rows = build(ws, get("/workshops/dashboard-charts", campaignId=c["id"], **Q)) if ws else []
            if rows: camps.append({"id": c["id"], "name": clean(c["name"]), "rows": rows})
        n = sum(len(c["rows"]) for c in camps)
        if not n: raise ValueError("Không có lớp workshop MB2 nào")
        q = requests.get(base + "mb2_media_month", headers=H, params={"month": "eq.all", "key": "eq.ws", "select": "data"}, timeout=30)
        q.raise_for_status()
        old = {c["id"]: c for c in (q.json()[0]["data"]["camps"] if q.json() else [])}
        for c in camps:
            o = len(old.pop(c["id"], {"rows": []})["rows"])
            if len(c["rows"]) < 0.5 * o: raise ValueError(f"Dừng: {c['name']} chỉ còn {len(c['rows'])} lớp, lần trước {o}")
        camps += old.values()  # chiến dịch cũ không còn trong danh sách mới nhất: giữ lại
        now = datetime.now(timezone.utc).isoformat()
        r = requests.post(base + "mb2_media_month?on_conflict=month,key", timeout=60,
                          headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"},
                          json=[{"month": "all", "key": "ws", "data": {"at": now, "camps": camps}, "updated_at": now, "updated_by": SOURCE}])
        if r.status_code >= 300: raise ValueError(f"Lỗi ghi Supabase: {r.status_code} {r.text}")
        l = [x for c in camps for x in c["rows"]]
        log(True, len(l), f"{sum(x['status'] == 'Done' for x in l)}/{len(l)} lớp hoàn thành · {sum(x['a'] for x in l)} học viên")
    except Exception as e:
        log(False, 0, str(e)); sys.exit(1)


if __name__ == "__main__":
    main()

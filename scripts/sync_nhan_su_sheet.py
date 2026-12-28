"""Đồng bộ tab BANG TONG (Google Sheet DATA NHÂN SỰ NỘI BỘ 2026 MB2) -> Supabase mb2_pg_staff.

Chạy bởi GitHub Action mỗi 6h00 sáng thứ 7 (giờ VN).
- Chỉ ghi khi dữ liệu Sheet thay đổi so với lần đồng bộ trước (so mã hash).
- Ghi đè snapshot hiện tại: upsert theo CODE; PG đang làm nhưng không còn trong Sheet -> chuyển "Nghỉ".
- Ô đã sửa tay trên Hub (bảng mb2_pg_manual) được giữ, trừ khi Sheet có giá trị MỚI cho đúng ô đó.
- Chặn an toàn: nếu Sheet có ít hơn 50% số PG đang làm hiện tại thì dừng, không ghi.

Biến môi trường (GitHub Secrets):
  GOOGLE_SA_JSON        nội dung file JSON của service account Google
  SUPABASE_URL          https://vznmndhevporybwsgznn.supabase.co
  SUPABASE_SERVICE_KEY  service_role key của Supabase
  SHEET_ID (tùy chọn)   mặc định là Sheet nhân sự MB2
  FORCE=1  (tùy chọn)   bỏ qua kiểm tra hash, luôn ghi
"""
import hashlib, json, os, re, sys, unicodedata
import requests
from google.oauth2 import service_account
from google.auth.transport.requests import Request

SHEET_ID = os.environ.get("SHEET_ID") or "1rn4T5iMIurpVNwWd2Z2zwdwc1pVndLTR83ELXkwearQ"
TAB = "BANG TONG"
SOURCE = "sheet-nhan-su"
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
SB_H = {"apikey": SB_KEY, "Authorization": f"Bearer {SB_KEY}", "Content-Type": "application/json"}


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "d")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]", "", s)


def col_key(h):  # giống colKey() trong dashboard
    n = norm(h)
    if not n: return None
    if re.match(r"^(code|ma|mapg|manv|msnv|manhanvien|mapgs)$", n) or re.match(r"^ma(pg|nv|so)", n): return "code"
    if re.search(r"hovaten|hoten|^ten(pg|nhanvien)?$", n): return "name"
    if re.search(r"khuvuc|^vung|area", n): return "area"
    if re.search(r"sizeshop|^size|loaishop|quymo", n): return "shop_size"
    if "trainer" in n: return "trainer"
    if re.search(r"^sale|^sales|quanlysale", n): return "sale"
    if re.search(r"kenh|channel", n): return "channel"
    if re.search(r"^shop|cuahang|tenshop|diemban", n): return "shop"
    if re.search(r"thamnien|seniority", n): return "seniority"
    if re.search(r"sao|star", n): return "stars"
    if re.search(r"trangthai|status|tinhtrang", n): return "status"
    return None


def to_pg(hd, r):
    p = {}
    for i, h in enumerate(hd):
        k = col_key(h)
        if k and k not in p:
            p[k] = r[i] if i < len(r) else ""
    if not str(p.get("code", "")).strip() or not str(p.get("name", "")).strip():
        return None
    st = str(p.get("stars", ""))
    p["stars"] = max(0, min(5, st.count("★") if "★" in st else int(re.sub(r"[^\d]", "", st) or 0)))
    p["seniority"] = int(re.sub(r"[^\d]", "", str(p.get("seniority", ""))) or 0)
    p["status"] = "Nghỉ" if re.search(r"nghi|off|thoi", norm(p.get("status"))) else "Đang làm"
    for k in ["code", "name", "area", "trainer", "sale", "channel", "shop", "shop_size"]:
        v = str(p.get(k, "") or "").strip()
        p[k] = v or None
    return p


def apply_manual(rows, manual):
    """Đắp phần sửa tay lên dữ liệu Sheet. Trả về (số ô giữ, các ô Sheet đã có giá trị mới, mã PG được giữ 'Đang làm')."""
    by = {p["code"]: p for p in rows}
    kept, stale, keep_on = 0, [], set()
    for m in manual:
        p = by.get(m["code"])
        if p is None:  # Sheet không có PG này
            if m["field"] == "status" and m.get("value") and not re.search(r"nghi|off", norm(m["value"])):
                keep_on.add(m["code"])
            continue
        new = norm(p.get(m["field"]))
        if new and new != norm(m.get("base")) and new != norm(m.get("value")):
            stale.append((m["code"], m["field"]))
        else:
            p[m["field"]] = m.get("value")
            kept += 1
    return kept, stale, keep_on


def log(ok, rows, msg):
    requests.post(f"{SB_URL}/rest/v1/mb2_sync_log", headers=SB_H,
                  json={"source": SOURCE, "ok": ok, "rows": rows, "message": msg[:500]}, timeout=30)
    print(("OK " if ok else "LỖI ") + msg)


def main():
    creds = service_account.Credentials.from_service_account_info(
        json.loads(os.environ["GOOGLE_SA_JSON"]),
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    creds.refresh(Request())
    r = requests.get(f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values/{requests.utils.quote(TAB)}",
                     headers={"Authorization": f"Bearer {creds.token}"}, timeout=60)
    r.raise_for_status()
    raw = r.json().get("values", [])
    hi = next((i for i, row in enumerate(raw) if any(col_key(c) == "code" for c in row) and any(col_key(c) == "name" for c in row)), -1)
    if hi < 0:
        log(False, 0, "Không thấy cột CODE / Họ và tên trong tab BANG TONG"); sys.exit(1)
    rows = {}
    for row in raw[hi + 1:]:
        p = to_pg(raw[hi], row)
        if p: rows[p["code"]] = p
    rows = list(rows.values())
    if not rows:
        log(False, 0, "Tab BANG TONG không có dòng hợp lệ"); sys.exit(1)

    digest = hashlib.sha256(json.dumps(sorted(rows, key=lambda x: x["code"]), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    last = requests.get(f"{SB_URL}/rest/v1/mb2_sync_log", headers=SB_H, timeout=30, params={
        "source": f"eq.{SOURCE}", "ok": "eq.true", "message": "like.*hash=*", "select": "message",
        "order": "ran_at.desc", "limit": 1}).json()
    if os.environ.get("FORCE") != "1" and last and f"hash={digest}" in last[0]["message"]:
        print(f"Không có dữ liệu mới (hash={digest}) — bỏ qua."); return

    cur = requests.get(f"{SB_URL}/rest/v1/mb2_pg_staff", headers=SB_H, timeout=60,
                       params={"select": "code,status", "limit": 10000}).json()
    active = {c["code"] for c in cur if not re.search(r"nghi|off", norm(c.get("status")))}
    if active and len(rows) < 0.5 * len(active):
        log(False, 0, f"Dừng: Sheet chỉ có {len(rows)} dòng, < 50% số PG đang làm ({len(active)}). Kiểm tra lại Sheet.")
        sys.exit(1)

    q = requests.get(f"{SB_URL}/rest/v1/mb2_pg_manual", headers=SB_H, timeout=60,
                     params={"select": "code,field,value,base", "limit": 10000})
    if q.status_code >= 300:  # không đọc được phần sửa tay thì không ghi đè
        log(False, 0, f"Dừng: không đọc được phần sửa tay: {q.status_code} {q.text}"); sys.exit(1)
    kept, stale, keep_on = apply_manual(rows, q.json())
    have = {p["code"] for p in rows}
    off = sorted(active - have - keep_on)
    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).isoformat()
    up_h = {**SB_H, "Prefer": "resolution=merge-duplicates,return=minimal"}
    for i in range(0, len(rows), 500):
        res = requests.post(f"{SB_URL}/rest/v1/mb2_pg_staff?on_conflict=code", headers=up_h, timeout=60,
                            json=[{**x, "updated_at": ts} for x in rows[i:i + 500]])
        if res.status_code >= 300:
            log(False, 0, f"Lỗi ghi Supabase: {res.status_code} {res.text}"); sys.exit(1)
    for i in range(0, len(off), 100):  # PG không còn trong Sheet -> Nghỉ
        ids = ",".join(f'"{c}"' for c in off[i:i + 100])
        res = requests.patch(f"{SB_URL}/rest/v1/mb2_pg_staff?code=in.({ids})", headers=SB_H, timeout=60,
                             json={"status": "Nghỉ", "updated_at": ts})
        if res.status_code >= 300:
            log(False, 0, f"Lỗi chuyển Nghỉ: {res.status_code} {res.text}"); sys.exit(1)
    for code, field in stale:  # Sheet đã có giá trị mới -> bỏ ghi nhớ sửa tay cũ
        requests.delete(f"{SB_URL}/rest/v1/mb2_pg_manual", headers=SB_H, timeout=30,
                        params={"code": f"eq.{code}", "field": f"eq.{field}"})
    on = sum(1 for p in rows if p["status"] == "Đang làm")
    log(True, len(rows), f"{len(rows)} PG ({on} đang làm), chuyển Nghỉ {len(off)}, giữ {kept} ô sửa tay · hash={digest}")


if __name__ == "__main__":
    main()

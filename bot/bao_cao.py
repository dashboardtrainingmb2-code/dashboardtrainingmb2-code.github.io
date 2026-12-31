"""Soạn báo cáo từ bản số liệu. Trainer chỉ nhận phần của mình."""
import hub_kpi

GROUPS = hub_kpi.GROUPS


def num(v):
    v = round(float(v), 1)
    text = f"{int(v):,}" if v == int(v) else f"{v:,.1f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def pct(v):
    return "—" if v is None else num(v) + "%"


def light(v):
    return "⚪" if v is None else "🟢" if v >= 80 else "🟠" if v >= 50 else "🔴"


def _title(month, who):
    return f"📊 KPI THÁNG {month['month'][5:]}/{month['month'][:4]} · {who}"


def _day(s):
    return f"{s[8:10]}/{s[5:7]}"


def _groups(score):
    out = []
    for g in GROUPS:
        items = [i for i in score["items"] if i["g"] == g]
        if score["g"][g] is None and not items:
            continue
        out.append(f"\n{light(score['g'][g])} {g}: {pct(score['g'][g])}")
        for i in items:
            line = f"  • {i['n']}: {num(i['a'])}/{num(i['t'])} {i['u']} · {pct(i['a'] / i['t'] * 100)}"
            out.append(line + (f" → cần thêm {num(i['need'])}" if i["need"] else ""))
    return out


def _footer(month, snapshot):
    src = " · ".join(f"{g} {_day(d)}" for g, d in month["sources"].items() if d)
    out = ["", f"Số liệu đến: {src}"] if src else [""]
    if month["ftf_mark"]:
        out.append(f"Đối tác tính theo mốc: {month['ftf_mark']}")
    made = snapshot["made_at"]
    out.append(f"Cập nhật {made[11:16]} {_day(made)} từ Trainer Hub")
    return out


def _empty(month, who):
    return f"{_title(month, who)}\nChưa có số KPI của tháng này trên Trainer Hub."


def trainer_report(snapshot, month_key, key):
    month = snapshot["months"][month_key]
    t = month["trainers"].get(key)
    if not t:
        return f"{_title(month, 'CÁ NHÂN')}\nChưa tìm thấy bạn trong danh sách trainer của Trainer Hub. Báo quản lý kiểm tra."
    if t["k"] is None:
        return _empty(month, t["name"])
    return "\n".join([_title(month, t["name"]), f"Tổng: {pct(t['k'])}", *_groups(t), *_footer(month, snapshot)])


def team_report(snapshot, month_key, area=None):
    month = snapshot["months"][month_key]
    score = month["areas"][area] if area else month["team"]
    who = area or "TOÀN ĐỘI MB2"
    if score["k"] is None:
        return _empty(month, who)
    out = [_title(month, who), f"Tổng: {pct(score['k'])}", *_groups(score)]
    if not area:
        out.append("\n■ KHU VỰC")
        rank = sorted(month["areas"].items(), key=lambda x: -(x[1]["k"] if x[1]["k"] is not None else -1))
        out += [f"  {light(s['k'])} {a}: {pct(s['k'])}" for a, s in rank]
    people = [t for t in month["trainers"].values() if not area or t["area"] == area]
    people.sort(key=lambda t: (t["k"] is None, -(t["k"] or 0)))
    out.append("\n■ TRAINER (Nội bộ | Đối tác | Truyền thông)")
    for t in people:
        if t["k"] is None:
            out.append(f"  ⚪ {t['name']}: chưa có số")
        else:
            out.append(f"  {light(t['k'])} {t['name']}: {pct(t['k'])} ({' | '.join(pct(t['g'][g]) for g in GROUPS)})")
    return "\n".join(out + _footer(month, snapshot))


def daily_month(snapshot, now):
    """Ngày 1 gửi số chốt của tháng trước; các ngày khác gửi tháng hiện tại."""
    this, last = now.strftime("%Y-%m"), sorted(snapshot["months"])[0]
    return last if now.day == 1 else this

#!/usr/bin/env bash
# bot            xem trạng thái
# bot chay       bật        | bot dung     tắt, mở Termux cũng không tự bật
# bot capnhat    lấy bản mới | bot go       gỡ hẳn, xóa cả khóa
D="$HOME/mb2bot/bot"; R="$D/runtime"
export PYTHONUTF8=1
running() { python - <<'P'
import socket, sys
s = socket.socket()
try: s.bind(("127.0.0.1", 47614))
except OSError: sys.exit(0)
sys.exit(1)
P
}
state() {
  python - "$R/health.json" <<'P'
import json, sys, time, os
p = sys.argv[1]
ok = os.path.exists(p) and time.time() - os.path.getmtime(p) < 90 and json.load(open(p))["connected"]
print("🟢 Bot đang chạy và đã nối DingTalk." if ok else "🔴 Bot chưa nối được DingTalk.")
sys.exit(0 if ok else 1)
P
}
turn_on() {
  mkdir -p "$R"; rm -f "$R/nghi"
  command -v termux-wake-lock >/dev/null && termux-wake-lock
  running || { rm -f "$R/health.json"; (cd "$D" && exec nohup python giu_bot.py) </dev/null >/dev/null 2>&1 & }
}
turn_off() {
  mkdir -p "$R"; touch "$R/nghi"
  if running; then
    echo 1 > "$R/dung.txt"
    for _ in $(seq 1 30); do running || break; sleep 1; done
  fi
  rm -f "$R/dung.txt" "$R/health.json"
  command -v termux-wake-unlock >/dev/null && termux-wake-unlock
  return 0
}
case "${1:-xem}" in
  chay)
    turn_on; echo "Đang bật bot..."
    for _ in $(seq 1 60); do state >/dev/null 2>&1 && break; sleep 1; done
    state ;;
  dung) turn_off; echo "Đã tắt bot. Bật lại: bot chay" ;;
  tu-chay) [ -e "$R/nghi" ] || turn_on; echo "Gõ  bot  để xem trạng thái." ;;
  capnhat) curl -fsSL https://dashboardtrainingmb2-code.github.io/bot/android/cai.sh -o "$HOME/cai.sh" && exec bash "$HOME/cai.sh" ;;
  go)
    turn_off
    sed -i '/mb2bot/d' "$HOME/.bashrc"; rm -rf "$HOME/mb2bot" "$HOME/.termux/boot/mb2bot" "$HOME/cai.sh" "$PREFIX/bin/bot"
    echo "Đã gỡ bot và xóa khóa khỏi điện thoại." ;;
  *) state; [ -f "$R/giu_bot.log" ] && tail -n 5 "$R/giu_bot.log" ;;
esac

#!/usr/bin/env bash
# Cài bot "Em Yêu Của Anh" trên điện thoại Android bằng Termux. Chạy lại lệnh này để sửa hoặc cập nhật.
set -e
REPO=https://github.com/dashboardtrainingmb2-code/dashboardtrainingmb2-code.github.io
DIR="$HOME/mb2bot"
export DEBIAN_FRONTEND=noninteractive
trap 'echo; echo "CHƯA XONG. Chụp màn hình này gửi lại để xử lý."' ERR

if [ -z "$TERMUX_VERSION" ]; then
  echo "Lệnh này chỉ chạy trong ứng dụng Termux."; exit 1
fi

echo "[1/5] Cập nhật Termux (có thể mất vài phút)..."
apt-get update -y
apt-get -y -o Dpkg::Options::="--force-confnew" full-upgrade
echo "[2/5] Cài Python..."
apt-get -y -o Dpkg::Options::="--force-confnew" install python python-pip python-cryptography git

echo "[3/5] Tải bot..."
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q --depth 1 origin main
  git -C "$DIR" reset -q --hard origin/main
else
  git clone -q --depth 1 --branch main "$REPO" "$DIR"
fi
cd "$DIR/bot"

echo "[4/5] Cài thư viện..."
# Bản thuần Python, không phải biên dịch trên điện thoại.
export AIOHTTP_NO_EXTENSIONS=1 MULTIDICT_NO_EXTENSIONS=1 YARL_NO_EXTENSIONS=1 \
       PROPCACHE_NO_EXTENSIONS=1 FROZENLIST_NO_EXTENSIONS=1
grep -vE '^(cryptography|cffi|pycparser)==' requirements.lock.txt > "$HOME/.mb2bot-lib.txt"
python -m pip install -q --disable-pip-version-check --no-deps -r "$HOME/.mb2bot-lib.txt"
rm -f "$HOME/.mb2bot-lib.txt"

echo "[5/5] Nhập khóa..."
python android/nhap_khoa.py

install -m 700 android/bot.sh "$PREFIX/bin/bot"
mkdir -p "$HOME/.termux/boot"
printf '#!%s/bin/sh\nexec bot chay\n' "$PREFIX" > "$HOME/.termux/boot/mb2bot"
chmod 700 "$HOME/.termux/boot/mb2bot"
touch "$HOME/.bashrc"
grep -q 'mb2bot' "$HOME/.bashrc" || echo 'bot tu-chay   # mb2bot' >> "$HOME/.bashrc"

trap - ERR
bot dung >/dev/null
bot chay

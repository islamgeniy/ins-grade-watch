#!/bin/sh
# Run as ec2-user on Amazon Linux 2023 after copying ins-grade-watch.env via SSH.
set -eu
cd "$(dirname "$0")"

if [ "$(id -un)" != ec2-user ] || [ "$HOME" != /home/ec2-user ]; then
    echo "Run as ec2-user on your Amazon Linux 2023 server." >&2
    exit 1
fi

config="$HOME/ins-grade-watch.env"
if [ ! -f "$config" ]; then
    echo "Copy your private .env to ~/ins-grade-watch.env first." >&2
    exit 1
fi
chmod 600 "$config"
for key in INS_LOGIN INS_PASSWORD TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID; do
    if ! grep -q "^$key=." "$config"; then
        echo "Missing $key in ~/ins-grade-watch.env." >&2
        exit 1
    fi
done

if ! command -v docker >/dev/null 2>&1; then
    sudo yum install -y docker
fi
sudo systemctl enable --now docker
sudo docker build --tag ins-grade-watch:local .
sudo install -m 644 ins-grade-watch-ec2.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable ins-grade-watch-ec2.service
sudo systemctl restart ins-grade-watch-ec2.service
echo "Service started. Confirm the first Telegram report before closing SSH."
echo "View logs with sudo journalctl -u ins-grade-watch-ec2 -n 30 --no-pager"

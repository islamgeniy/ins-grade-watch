#!/bin/sh
# Run on your Mac to install this folder's code on the EC2 server.
# Usage: sh update-ec2.sh SERVER_IP [KEY_FILE]
# Keeps the server's settings, INS session and grade history. Sends no secrets.
set -eu
cd "$(dirname "$0")"
if [ "$#" -lt 1 ]; then
    echo "Usage: sh update-ec2.sh SERVER_IP [KEY_FILE]" >&2
    exit 1
fi
host="ec2-user@$1"
key="${2:-$HOME/Downloads/ins-watch.pem}"
files="Dockerfile .dockerignore requirements.txt watch.py grades.py mini_app.py monitor.py portal.py settings.py telegram_bot.py transcript.py views.py"

# Single quotes: everything in here runs on the server.
remote='
set -eu
umask 077
cd "$HOME/ins-grade-watch"
service=ins-grade-watch-ec2
new=$(mktemp -d ./new-version.XXXXXXXX)
tar -xzf - -C "$new"
[ -f "$new/views.py" ] || { echo "Incomplete upload. Nothing changed." >&2; exit 1; }
echo "Building the new version. The current watcher keeps running."
sudo -n docker build --quiet --tag ins-grade-watch:new "$new" </dev/null
old=$(mktemp -d ./before-update.XXXXXXXX)
for file in Dockerfile .dockerignore requirements.txt *.py; do
    [ ! -f "$file" ] || cp -p "$file" "$old/"
done
cp "$new"/*.py "$new/Dockerfile" "$new/.dockerignore" "$new/requirements.txt" .
sudo -n docker tag ins-grade-watch:local ins-grade-watch:previous </dev/null
sudo -n docker tag ins-grade-watch:new ins-grade-watch:local </dev/null
echo "Previous files saved in ~/ins-grade-watch/$old. Restarting."
sudo -n systemctl restart "$service" </dev/null
run=$(sudo -n systemctl show -p InvocationID --value "$service" </dev/null)
for step in $(seq 1 36); do
    sleep 5
    output=$(sudo -n journalctl "_SYSTEMD_INVOCATION_ID=$run" -o cat --no-pager </dev/null)
    case $output in
        *"INS checked."*) echo "Updated. INS checked. Send /start to your bot."; exit 0 ;;
        *"Sign-in paused."*) echo "Updated, but INS sign-in is paused. Send /status to your bot."; exit 1 ;;
        *"INS asked for another login."*)
            echo "Updated. INS wants a new sign-in, which happens within 10 minutes. Send /status."
            exit 0
            ;;
    esac
    sudo -n systemctl is-active --quiet "$service" </dev/null || break
done
echo "The first check is unconfirmed. Recent logs follow." >&2
sudo -n journalctl -u "$service" -n 12 -o cat --no-pager </dev/null
exit 1
'
# Leave out macOS metadata files.
# shellcheck disable=SC2086
COPYFILE_DISABLE=1 tar --no-xattrs -czf - $files | ssh -i "$key" "$host" "$remote"

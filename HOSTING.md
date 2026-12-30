# Other ways to keep it running

For Amazon EC2, see [AWS.md](AWS.md). Run only one copy of the watcher per bot, and stop the one on your computer first.

> [!IMPORTANT]
> On 30 December 2026, INS stopped answering from outside Uzbekistan. Before you set up a server, check that this command prints `200` on it:
>
> ```sh
> curl -s -o /dev/null -m 15 -w '%{http_code}\n' https://ins.inha.uz/
> ```

## Your own Linux computer

This works on Debian 12 or 13 with systemd. Use a regular account with sudo access. Clone the project to `~/ins-grade-watch`, copy your completed `.env` there privately, then run

```sh
cd ~/ins-grade-watch
chmod 600 .env
sudo apt-get update
sudo apt-get install -y python3-venv chromium
sh start.sh run --once
mkdir -p ~/.config/systemd/user
cp ins-grade-watch.service ~/.config/systemd/user/
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now ins-grade-watch.service
```

| Task | Command |
| --- | --- |
| See recent activity | `journalctl --user -u ins-grade-watch -n 20 --no-pager` |
| Restart | `systemctl --user restart ins-grade-watch` |
| Stop for good | `systemctl --user disable --now ins-grade-watch` |

[Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) also offers small Linux machines. Oracle can reclaim idle ones.

## Railway

Railway's servers are outside Uzbekistan, so this needs INS to be reachable from abroad. The [free plan](https://docs.railway.com/pricing/free-plan) has a monthly usage limit, and the service stops when it runs out.

1. Create an empty project with one service. Under **Variables**, add the settings from your `.env`.
2. Attach a [volume](https://docs.railway.com/volumes) at `/data` before the first deployment. It keeps your session, history and unsent alerts.
3. Deploy from the project folder with the [Railway CLI](https://docs.railway.com/cli/up).

   ```sh
   railway login
   railway link
   railway up
   ```

4. Keep the default start command, with one replica and no domain or port. The logs should show **INS checked**.

GitHub Actions is not a suitable host. Its [terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features) limit it to project development, and scheduled runs can be delayed or dropped.

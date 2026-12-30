# INS Grade Watch

This personal Telegram bot reads **Courses → Course Evaluation → Grade** at [Inha University in Tashkent](https://ins.inha.uz/). It checks once on startup, then waits 60 seconds between successful checks. Use your own student account and follow your university's rules on automated access.

**To keep it running when your Mac is off, follow [the Amazon Linux 2023 guide](AWS.md).** There is also a [Railway option](#railway-free). Choose one running copy per bot. Two copies can duplicate alerts and compete for Telegram updates.

## What arrives in Telegram

The first successful check sends your full grade list, which counts as the baseline. After that you get one short message when a grade is posted or changed.

```text
📬 New grade

A+ · Operating System

▰▰▰▰▱▱▱  3 of 7 posted
GPA 4.30 (was 4.25)
```

The bot adds these commands to the menu in your paired chat. Messages also have buttons for them.

| Command | What it does |
| --- | --- |
| `/grades` | Shows all courses from the last successful check, without contacting INS |
| `/check` | Checks INS right away, at most once every 20 seconds |
| `/status` | Shows whether checks are working, when the last one succeeded and when the next one is due after a problem |
| `/help` | Lists the commands |

The bot answers only the paired private chat. Times are in Tashkent time. A grade briefly disappearing does not cause another alert when it reappears. Changes to totals alone do not trigger alerts. All message text is in `views.py`.

If INS sign-in fails, checks pause and the bot keeps answering. **Try signing in again** submits your saved password once more. If your password changed, update it on the server first and restart the watcher.

## Mini app

The bot can open a small app inside Telegram with your grades, your overall GPA and GPA by term, a grade breakdown, past terms, a posting timeline and a GPA calculator. [See it with sample data](https://islamgeniy.github.io/ins-grade-watch/).

It is a static page in `docs/`, and it holds nobody's grades. The bot puts your last successful check in the private button's link, after `#`. Browsers do not send that part to the page's host, and the page is blocked from sending data anywhere. The link is stored in your Telegram chat, like the bot's messages.

1. Fork this repository. In **Settings → Pages**, choose **Deploy from a branch**, then `main` and `/docs`.
2. Add your page's address to `.env`, then restart the watcher.

```dotenv
MINI_APP_URL=https://YOUR_NAME.github.io/ins-grade-watch/
```

A **Grades** button appears beside the message box, and grade messages get an **Open app** button. Buttons under older messages keep showing the grades from that moment. Leave the setting empty to turn the app off.

Past terms and credits come from **Academic Results → View Grades and Standings**. The bot reads that transcript when it starts and then once a day. It also contains your name and national ID number, so the bot takes only the course rows and the overall GPA, and leaves the rest in the browser page. If the transcript cannot be read, everything else keeps working and the calculator asks for credits instead.

The overall GPA is a credit-weighted average on the 4.5 scale, including grades posted this term. The app says so if INS shows a different number. This term's GPA history starts when you first run this version.

## Prepare the private .env on your Mac

1. Stop the old watcher with **Ctrl+C**. Get the code with the command below. Existing pairing and history normally live in `~/.ins-grade-watch/`, outside the project. To update later, run `git pull`. Your `.env` is ignored by Git and stays in place.
2. With Python 3.10 or later installed, open Terminal and run

```sh
git clone https://github.com/islamgeniy/ins-grade-watch.git ~/ins-grade-watch
cd ~/ins-grade-watch
sh start.sh env
```

3. Enter your INS student ID and password at the hidden prompts. The helper reuses your existing Telegram pairing. If you need a bot, send `/newbot` to [@BotFather](https://t.me/BotFather), paste its token into the local prompt, open the one-time link, and tap **Start**. The helper obtains your chat ID without another bot.
4. The helper creates a private, **unencrypted** `.env` with mode 600. It refuses to replace edited values. To edit it yourself, use `nano .env`. In Finder, press **Command+Shift+.** to show hidden files.

`.env.example` lists the settings for server use.

```dotenv
INS_LOGIN=
INS_PASSWORD=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
CHECK_INTERVAL_SECONDS=60
MINI_APP_URL=
```

Use one literal value per line, immediately after the first equals sign. No wrapping quotes, shell commands or inline comments. Symbols such as `$`, `#` and `=` are preserved. Do not run `source .env`. A private chat ID is a positive number. Your hosting provider's environment variables take precedence. The allowed interval is 30 to 86400 seconds.

Keep credentials out of Git, screenshots, chat and public logs. The Docker build and Railway upload ignore the secret file. A host administrator and anyone with Docker administrative access can read runtime credentials. Telegram bot conversations are cloud chats and grade details may appear in notification previews.

## Local use

- For manual sign-in, leave the private values blank and run `sh start.sh`. On first use, follow Telegram pairing, sign in via the browser and open **Courses → Course Evaluation**. Press Enter in Terminal with that table visible. This stores a session. It works while your Mac is awake and connected.
- For unattended sign-in with the completed `.env`, run `sh start.sh run`. This also works on a new machine with no existing session. A saved account should belong to the same student. Keep one account per user or Docker volume.
- Check once with `sh start.sh run --once`. This can send real alerts. To change the interval for one run, use `sh start.sh run --interval 120`.
- After a sign-in pause, stop the watcher and run `sh start.sh setup`, then `sh start.sh run`. With an empty `.env`, the legacy `setup --auto-login` option stores credentials in the private access file. With a filled `.env`, setup uses those settings.
- Use `sh start.sh setup --new-term` when the next semester's courses are showing. To replace a pairing stored locally, use `sh start.sh setup --pair` with empty Telegram settings. With host variables, change the token and chat ID in your private settings.

## Railway Free

[Railway Free](https://docs.railway.com/pricing/free-plan) currently includes $5 of monthly resource usage, 0.5 GB RAM per service and one 0.5 GB volume. Confirm the limits in your dashboard, especially during the transition from a new account's trial. The Free plan sleeps after 5–10 minutes of outbound inactivity. This worker polls Telegram for commands and INS for grades, so it normally has regular outbound traffic. Free services stop if the credit runs out, and limited trials may restrict network access. Continuous uptime is not guaranteed.

1. Create an empty Railway project and one empty service. In **Variables**, enter the four private settings individually from your local `.env` and the interval. Use a dedicated bot and a single replica.
2. Attach a [persistent volume](https://docs.railway.com/volumes) at **`/data`** before the first deployment. The browser session, history and unsent alerts survive restarts there.
3. In the project folder on your Mac, use the [Railway CLI](https://docs.railway.com/cli/up) to deploy. Select that project and service.

```sh
railway login
railway link
railway up
```

4. Railway detects the Dockerfile. Keep the default start command. No domain, inbound port, health URL or cron job is required. Check the deploy logs for **INS checked** and send `/grades` to the paired chat. Review actual usage after the first day. If memory runs out, use a larger VM such as the EC2 option.

GitHub is useful for a private copy of the source with secrets excluded. [GitHub Actions terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features) limit hosted runners to project development activities. A personal 24/7 watcher belongs on a worker or VM. [Scheduled Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) also have a five-minute minimum and can be delayed or dropped.

## Other always-on Linux machines

A spare Linux computer works if it stays online. [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) also offers eligible VMs. Check availability and the Always Free label in your home region. Oracle can reclaim idle VMs. A small Ampere A1 Ubuntu VM with 1 OCPU and 2 GB RAM fits within its listed limits.

On a Debian 12/13 computer with systemd, use a regular account with sudo access. Clone the project to `~/ins-grade-watch` and transfer the completed `.env` there privately. Then run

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
journalctl --user -u ins-grade-watch.service -n 20 --no-pager
```

Restart with `systemctl --user restart ins-grade-watch.service`. Stop and disable automatic startup with `systemctl --user disable --now ins-grade-watch.service`. The Amazon Linux guide uses a different system service.

## Reliability and tests

- INS credentials are filled only for the recognized HTTPS portal login. Checks pause after a failed automatic sign-in, until you tap the retry button or run setup. After a successful one, it waits at least ten minutes before signing in again. It cannot complete CAPTCHA, MFA or university evaluations for you.
- On portal errors, the bot preserves its last known grades, slows down checks and warns once after three failures. It reports recovery. Check that INS works from the actual server. A 503 or a blocked network can prevent access from a cloud data center.
- The reader expects the English headings Course Number, Class Number, Course Title and Grade in the same HTML table. A new layout or grade format may require an update. Verify the first report against INS.
- Unsent reports remain queued across restarts. An interruption just after Telegram accepts a message may cause duplicate delivery. Long reports are split at line boundaries. A stopped watcher cannot answer commands or send a warning.
- Private files are in `~/.ins-grade-watch/` locally or `/data/state` in the container. Protect these like your password. Avoid copying a live session between machines.

After installing the local app, run `.venv/bin/python -m unittest discover -s tests -v`. Tests use synthetic portal pages in Chromium and simulated Telegram calls. They require no real credentials.

## License

[MIT](LICENSE)

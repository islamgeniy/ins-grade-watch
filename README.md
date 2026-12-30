# INS Grade Watch

A personal Telegram bot that watches your grades on [INS](https://ins.inha.uz/), the student portal of Inha University in Tashkent. It checks every minute and messages you when a grade is posted or changed.

<p align="center">
  <img src="images/grades.png" width="31%" alt="Grades tab: this term drawn as a constellation above the list of courses and grades" />
  <img src="images/statistics.png" width="31%" alt="Statistics tab: overall GPA, GPA by term and grade breakdown" />
  <img src="images/calculator.png" width="31%" alt="Calculator tab: expected grades and the GPA they would give" />
</p>

<p align="center"><a href="https://islamgeniy.github.io/ins-grade-watch/">Try the mini app with sample data</a></p>

## What you get

- **Alerts.** One short message for each new or changed grade.
- **Grades.** This term as a constellation. Better grades are bigger stars.
- **Statistics.** Overall GPA, GPA by term, grade breakdown, past terms and a posting timeline.
- **Calculator.** Pick expected grades and see your term and overall GPA. Credits come from INS.

```text
📬 New grade

A+ · Operating System

▰▰▰▰▱▱▱  3 of 7 posted
GPA 4.30 (was 4.25)
```

| Command | What it does |
| --- | --- |
| `/grades` | Shows all courses from the last successful check |
| `/check` | Checks INS right away, at most once every 20 seconds |
| `/status` | Shows whether the watcher is working |
| `/help` | Lists the commands |

## Set it up

You need Python 3.10 or later, your own INS account and a bot from [@BotFather](https://t.me/BotFather) (send it `/newbot`).

1. Get the code and enter your details. The helper asks for your INS sign-in and your bot's token, then connects the bot to your chat.

   ```sh
   git clone https://github.com/islamgeniy/ins-grade-watch.git ~/ins-grade-watch
   cd ~/ins-grade-watch
   sh start.sh env
   ```

2. Start the watcher. The first check sends your full grade list.

   ```sh
   sh start.sh run
   ```

It runs while the terminal is open and the computer is awake. To update later, stop it with **Ctrl+C**, run `git pull` and start it again.

Prefer not to save your password? Skip step 1's last command and run `sh start.sh`. You sign in through a browser window, and again whenever INS ends the session.

## Turn on the mini app

1. Fork this repository. In **Settings → Pages**, choose **Deploy from a branch**, then `main` and `/docs`.
2. Add your page's address to `.env` and restart the watcher.

   ```dotenv
   MINI_APP_URL=https://YOUR_NAME.github.io/ins-grade-watch/
   ```

A **Grades** button appears beside the message box, and grade messages get an **Open app** button. Buttons under older messages keep showing the grades from that moment.

## Settings

Settings live in `.env`. Write one value per line, without quotes. Environment variables with the same names take precedence.

| Setting | Meaning |
| --- | --- |
| `INS_LOGIN`, `INS_PASSWORD` | Your INS sign-in |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Your bot and your private chat |
| `CHECK_INTERVAL_SECONDS` | Seconds between checks, from 30 to 86400. The default is 60 |
| `MINI_APP_URL` | Your mini app page. Leave it empty to turn the app off |

## Common tasks

Stop the watcher before you run any of these, then start it again.

| Task | Command |
| --- | --- |
| Check once and exit | `sh start.sh run --once` |
| Start a new semester | `sh start.sh setup --new-term` |
| Changed your INS password | Update `.env`, then `sh start.sh setup` |
| Connect a different bot | Update `.env`. If its Telegram lines are empty, `sh start.sh setup --pair` |

## Keep it running

To run it without your computer, use [Amazon EC2](AWS.md), or [Railway or your own Linux machine](HOSTING.md). Run only one copy per bot. Two copies send duplicate alerts and compete for commands.

> [!IMPORTANT]
> On 30 December 2026, INS stopped answering from outside Uzbekistan. Until that changes, the watcher only works on a computer in Uzbekistan.

## Good to know

- Alerts come from **Courses → Course Evaluation**. Past terms and credits come from **Academic Results**, read once a day.
- The overall GPA is a credit-weighted average on the 4.5 scale, including grades posted this term. The app says so if INS shows a different number.
- If INS is down, the bot keeps your last grades, checks less often, and tells you when it is back.
- It reads the English version of INS. A new page layout may need a code update, so compare the first report with INS.
- It cannot complete a CAPTCHA, a two-step sign-in or a course evaluation for you.

## Privacy and security

Your details stay on the computer that runs the bot and in your own Telegram chat. [SECURITY.md](SECURITY.md) explains what is stored, where your grades travel, and what to do if something leaks. Use your own account and follow your university's rules on automated access.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```

They use invented data and need no real credentials.

## License

[MIT](LICENSE). The fonts in `docs/fonts` are under the SIL Open Font License.

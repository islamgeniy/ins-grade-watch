# Security and privacy

The bot handles your INS password, your bot's token and your grades. It runs on your own computer or server. There is no shared server, and nobody else receives your data.

## What is stored, and where

| What | Where |
| --- | --- |
| INS sign-in, bot token, chat ID | `.env` in the project folder |
| INS session, grade history, unsent alerts | `~/.ins-grade-watch/`, or `/data/state` in the container |

These files are **not encrypted**. The helper makes them readable only by your user account, and Git, Docker and Railway uploads ignore `.env`. Treat both places like your password.

- Never commit, share or screenshot these files, and keep them out of chats and public logs.
- Do not run `source .env`. The bot reads it as plain text, so symbols such as `$` and `#` are safe there but not in a shell.
- On a server, its administrators and anyone with Docker access can read these values.
- Do not copy a live session between computers.
- `setup --auto-login` saves your INS sign-in in `~/.ins-grade-watch/access.json` instead of `.env`.

## Signing in to INS

- Your password is entered only on the INS sign-in page at `https://ins.inha.uz`.
- After a failed sign-in, checks pause until you tap **Try signing in again** or run setup. A wrong password is never sent again and again.
- After a successful sign-in, the bot waits at least ten minutes before signing in again.

## Telegram

- The bot answers only the private chat it is paired with, and ignores everyone else.
- Bot chats are cloud chats, so Telegram stores the messages. Grades can also appear in notification previews.
- Messages are sent with forwarding and saving turned off.

## The mini app

- The page is public and holds nobody's grades. The bot puts them in your private button's link, after `#`. Browsers do not send that part to the page's host.
- The page's rules block it from sending data to other sites. It loads one outside script, Telegram's own.
- The link itself contains your grades. **Do not share it.**
- The page's code can read the grades you open in it. Host your own copy instead of using someone else's address.
- Your expected grades and any credits you enter stay on your device.

## The transcript

The INS transcript file also contains your name and national ID number. The bot takes only the course rows and the overall GPA. The rest never leaves the browser page and is never saved.

## If something leaks

1. **INS password:** change it on INS, update `.env` and run `sh start.sh setup`.
2. **Bot token:** send `/revoke` to [@BotFather](https://t.me/BotFather), put the new token in `.env` and restart the watcher.
3. **Files from `~/.ins-grade-watch/`:** change your INS password.

## Report a problem

[Open an issue](https://github.com/islamgeniy/ins-grade-watch/issues) and describe the problem in general terms. Issues are public, so leave out passwords, tokens, links from your bot and real grades.

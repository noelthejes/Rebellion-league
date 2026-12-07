# Rebellion League robot

Runs the eFootball league on Discord **for free**, with a public league website.
There's no server to pay for. GitHub Actions wakes the robot about every 15 minutes, and each time it:

1. reads admin commands typed in `#league-admin`
2. reads results players typed in each division's results channel
3. checks the ✅ / ❌ reactions on reported results
4. auto-confirms results nobody disputed within 24h
5. saves result screenshots and (with a free Gemini key) reads the match stats off them
6. makes the daily post once its time has passed: yesterday's results, talking points,
   overdue matches, table with form, today's fixtures and deadline
7. updates `docs/data.json`, which the website reads

The league data lives in `data/league.sql` (readable text). Each change is a commit,
so the history doubles as an audit log.

## Players: how to report a result

In the results channel, type any of:
- `@Home 2-1 @Away`
- `2-1 @Opponent`, with your score first
- `@Opponent 1-2`, with their score first

The robot replies within about 15 minutes, and the opponent taps ✅ (or ❌ if it's wrong).

## Website

`docs/` is a static, interactive site (GitHub Pages): home, one page per division (table with
home/away/last-5 views, fixtures, results, stats, title-race chart), player profiles, match pages
with AI-read stats and screenshots, head-to-head, records and history. Preview it with made-up
data at `…/?demo` (regenerate with `python3 tools/make_demo.py`).

Edit `docs/league-info.json` for the Discord invite link, upcoming divisions and the original-era
history (champions, records, legends).

## Screenshots and match analysis

Players post the eFootball result/stats screenshot in the results channel, with the result message or
on its own (it's attached to their latest match). Add a `GEMINI_API_KEY` repository secret
(free key from https://aistudio.google.com/apikey) and the robot reads possession, shots, passes,
tackles, saves, goalscorers and more. If the screenshot's score doesn't match the recorded score, admins
are told in #league-admin.

## Admin commands (in #league-admin)

```
!help
!create 2nd Division #fixtures #results 18:00
!add 2nd Division @p1 @p2 @p3 ...
!remove 2nd Division @p
!start 2nd Division             (add "single" for one round instead of home and away)
!set 2nd Division time 19:30     (also: promote 10, relegate 2, perday 2, season Season 2)
!result @home 3-1 @away          (add "md 5" to correct an older match)
!forfeit @winner @loser
!postnow 2nd Division
!autoregister 2nd Division on   (members who join the server are added until kick-off)
!sync
!status
```
You can leave out the division name while only one division exists.

## Two divisions next season

`!create 1st Division #d1-fixtures #d1-results 18:00`, then add its players. Each
division has its own channels, table, post time and promotion and relegation marks.
The website lists every division.

## One-time setup

1. Discord: create the server, `#fixtures`, `#results` and a **private** `#league-admin`
   channel, and give the bot access to all of them. Create the bot with **Message Content
   Intent** switched on, then invite it with View Channels, Send Messages, Read Message History,
   Add Reactions and Embed Links.
2. GitHub: create a **public** repository from these files. Public repositories get free Actions
   minutes and free Pages.
3. Repository **Settings → Secrets and variables → Actions → New repository secret**: name it
   `DISCORD_TOKEN` and paste the bot token as the value.
4. **Settings → Pages**: Deploy from a branch, `main`, folder `/docs`.
5. **Actions** tab: enable workflows, open "League robot" and click **Run workflow**.
   The bot says hello in `#league-admin`.

Notes:
- GitHub can run scheduled jobs a few minutes late, so posts arrive within roughly 15 to 30 minutes of the set time.
- GitHub pauses schedules in repositories with no activity for 60 days. The robot's own
  commits keep it active while a season runs. Between seasons, re-enable it from the Actions tab.

## Tests

`python3 -m pytest -q tests`. This includes a full simulated 12-player season driven through a fake Discord.

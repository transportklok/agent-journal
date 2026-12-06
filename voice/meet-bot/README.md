# Journal Voice's Meet bot

A container that joins a Google Meet as Journal Voice: Chrome on a virtual display (Xvfb), a virtual speaker and microphone
(PulseAudio), and the join and media code of [RichardQuiros/google-meet-bot](https://github.com/RichardQuiros/google-meet-bot)
(MIT, pinned in the `Dockerfile` with its hash; licence in `THIRD_PARTY_LICENSE` and at `/app/LICENSE` in the image).

## Audio

Chrome plays the meeting into the sink `meet_in`; the bot records `meet_in.monitor`. The bot speaks into the sink `voice_out`,
whose monitor is the source `voice_mic`, Chrome's microphone. The two paths never meet, and Meet sends nobody their own voice,
so the bot never hears itself. `selftest` proves the graph without a meeting.

## Modes

```sh
sh voice/meet-bot/host/bot.sh build   # docker build, tagged journal-voice:latest
docker run --rm -v "$PWD/out:/out" journal-voice selftest
docker run --rm -v "$PWD/out:/out" -v voice-profile:/app/tmp/profiles -e MEET_URL=https://meet.google.com/abc-defg-hij journal-voice join
docker run --rm -p 6080:6080 -v voice-profile:/app/tmp/profiles -e VNC_PASSWORD=... journal-voice signin
```

`join` prints one JSON line per state, `lobby`, `admitted`, `joined`, `ended` (`denied` when nobody lets it in), and writes
to `/out`: `states.jsonl`, a screenshot per state, `sentence.wav` (what it said), `heard.wav` (what the meeting said) and
`report.json` (when it spoke, how much speech it heard, and `bot_heard_itself`: whether `heard.wav` was loud while it spoke).
Its settings: `MEET_URL`, `BOT_DISPLAY_NAME` (Journal Voice), `MAX_SECONDS` (600, then it leaves), `SAY_TIMES` (3),
`SAY_GAP_SECONDS` (20), `TEST_SENTENCE`.

With `GPT_LIVE=1` the paid GPT-Live session (billed per open second, silent ones included) is open only while someone
else is in the call. It opens once the call shows another participant (distinct `data-participant-id` tiles, or Meet's
"only one here" notice), never at join. The session is closed and the bot leaves when it has been alone for 10 seconds
after others were there, when nobody came within 2 minutes, when the meeting ends, at `MAX_SECONDS`, on an error and on SIGTERM or SIGINT. `states.jsonl`
notes each change in `others`, `gpt_live` `started` and `stopped` with its reason, and `report.json` says `left_because`.
`host/exchange.sh` and `host/questions.sh` stop once their container stops, and the workflow removes the container in an
always-run step.

`signin` runs a plain Chrome, not driven by any program, on the profile in `/app/tmp/profiles`, shown at
`http://<host>:6080/vnc.html` behind `VNC_PASSWORD`. Sign in there once as the bot's own Google account; `join` then uses
that profile and joins as that account. Without a signed-in profile it joins as a guest someone in the call admits.

## The journal on the host

`host/exchange.sh <container>` posts each session offer with the key and adds `journal call briefing` to its instructions:
4 to 5 pages built from the journal record (work in hand, plans, what waits on the user, blocked, open and finished tasks,
decisions and rules of the last `calls.recent_days` days, releases and environments, the day's incidents), read fresh for
every session, every secret value masked and quoted code left out. `host/questions.sh <container>` serves the `ask_journal` tool: a
question the bot leaves in `/gl-io/questions/<id>.json` becomes a journal message to the main agent (`journal call ask`), and
the agent's reply (`journal call answer <message>`) goes to `/gl-io/answers/<id>.txt` for the bot to speak. The questions are
read-only: a change asked for in a call goes through the journal's normal workflow as a task.

`sh host/roundtrip.sh [out folder]` (a paid session; it starts the container without `--rm` and `host/exchange.sh` and
`host/questions.sh` beside it, and keeps the container, its log and the loops' logs) is a recorded call
without a meeting: espeak-ng asks overview questions into `meet_in`, then a deeper one that makes the bot call `ask_journal`;
it writes `roundtrip.json` (each question, what the bot said, the tool calls and the main agent's answer) and
`roundtrip-bot.wav`. `ASK_JOURNAL_SECONDS` (120) is how long the bot waits for the main agent's reply before it says it will come back to it;
it says it is checking at once. The report is written also when the run ends early. The exchange starts no session when
`journal call briefing` fails, and a question the journal refuses is answered at once with that.

## A call from the journal

`host/call.sh <request> [image]` asks the journal for the request's Meet (`journal call start --request <key>`): the first
time the journal creates it as admin@ through the Meet REST API (`spaces.create`, OAuth client in the secrets
`MEET_OAUTH_CLIENT_ID`, `MEET_OAUTH_CLIENT_SECRET` and the token response `MEET_OAUTH_TOKEN_RESPONSE`, whose `refresh_token` is used), and every repeat of the same request gets
the same Meet. It then starts the bot in it with `host/bot.sh <call> <meet>` (also what the journal runs itself when the setting
`calls.bot_command` is `sh agent-journal/voice/meet-bot/host/bot.sh {call} {meet}`, as the call button does) beside `exchange.sh`, `questions.sh` and `host/states.sh`, which records each
state the bot prints on the journal's call (`journal call state <call> <state>`). `lobby` means the bot is waiting to be
let in; `login_expired` means the signed-in profile reached Meet as a guest, so the bot leaves instead of knocking and
admin@ must sign it in again (`signin`); `denied` means Meet refused it. `EXPECT_SIGNED_IN=0` lets a guest knock.
A bot that stops without `ended`, `denied` or `login_expired` (a failed join, a container that died) is recorded as
`ended`, so the call closes and the next request starts a new one.

The journal runs `calls.bot_command` itself the moment the Meet exists, with `CALL_OPENED_AT` (epoch seconds). To skip the
container's cold start (seconds, more on a loaded host), `bot.sh standby` keeps one bot, `journal-voice-standby`, started
and waiting with its display, audio and code loaded; a call renames it to `journal-voice-call-<call>` and hands it the
Meet in `/tmp/handover.json`, and the next standby starts at once. With no standby running the call starts cold. The bot
goes straight to the Meet (upstream's google.com warm-up is skipped), and every state line in the call's log carries
`since_call_s`, the seconds since the call opened. After `bot.sh build`, stop the standby so the next one runs the new image.

The call button at the main agent in the viewer posts `/journal/calls` with a key per click and opens the waiting tab
(`#/call/<call>`) in the same click; a second click while a call goes on gets the same call, a blocked tab is offered as a
link, a busy main agent is said plainly, and an expired login links to the Secrets page. The bot prints `live` once its GPT
session has started, and the waiting tab then goes to the Meet.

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
docker build -t journal-voice voice/meet-bot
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
after others were there, when nobody came within 2 minutes, when the meeting ends, at `MAX_SECONDS`, on an error and on SIGTERM or SIGINT. `states.jsonl` notes each change in `others`,
`gpt_live` `started` and `stopped` with its reason, and `report.json` says `left_because`. `host/exchange.sh` stops once
its container stops, and the workflow removes the container in an always-run step.

`signin` runs a plain Chrome, not driven by any program, on the profile in `/app/tmp/profiles`, shown at
`http://<host>:6080/vnc.html` behind `VNC_PASSWORD`. Sign in there once as the bot's own Google account; `join` then uses
that profile and joins as that account. Without a signed-in profile it joins as a guest someone in the call admits.

#!/bin/sh
# Journal Voice in the Meet of a journal call: the bot joins with the signed-in profile and live voice, and the host serves
# the session offer (with a fresh briefing), the delegated questions and the bot's states for that call. This is the
# command the journal's setting calls.bot_command names: sh agent-journal/voice/meet-bot/host/bot.sh {call} {meet}
# Usage: bot.sh <call> <meet url> [image, journal-voice]; leaves the five running (the fifth keeps the call's log).
# bot.sh build: builds the image and tags it journal-voice:latest, the image a call starts when none is named.
if [ "$1" = build ]; then
  exec docker build -t "${BUILD_TAG:-journal-voice:latest}" "$(dirname "$0")/.."
fi
call=${1:?usage: bot.sh <call> <meet url> [image]}
url=${2:?usage: bot.sh <call> <meet url> [image]}
image=${3:-journal-voice}
c="journal-voice-call-$call"
here=$(dirname "$0")
docker run -d --rm --name "$c" --shm-size=1g -v journal-voice-profile:/app/tmp/profiles/journal-voice -e MEET_URL="$url" \
  -e MEET_CHROME_PATH=/app/journal-voice/chrome-present.sh -e JOURNAL_URL="${JOURNAL_URL:-http://127.0.0.1:8421}" --network host -e DISPLAY=":$((100 + call % 800))" \
  -e GPT_LIVE="${GPT_LIVE:-1}" -e SAY_TIMES=0 -e MAX_SECONDS="${MAX_SECONDS:-1800}" "$image" join >/dev/null || exit 1
setsid nohup sh "$here/exchange.sh" "$c" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/questions.sh" "$c" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/keep_log.sh" "$c" "$call" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/states.sh" "$c" "$call" >/dev/null 2>&1 < /dev/null &
echo "call $call: $url (container $c)"

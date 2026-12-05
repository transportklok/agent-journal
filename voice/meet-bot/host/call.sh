#!/bin/sh
# One Journal Voice call for a call request: the journal creates the Meet (once per request), the bot joins it with the
# signed-in profile and live voice, and the host serves the session offer, the delegated questions and the bot's states.
# Usage: call.sh <request> [image, journal-voice]; prints the call and its Meet, and leaves the four running.
request=${1:?usage: call.sh <request> [image]}
image=${2:-journal-voice}
started=$(${JOURNAL:-journal} call start --request "$request") || exit 1
call=$(printf '%s\n' "$started" | sed -n 's/^call \([0-9]*\): .*/\1/p')
url=$(printf '%s\n' "$started" | sed -n 's/^call [0-9]*: \(https:.*\)/\1/p')
c="journal-voice-call-$call"
here=$(dirname "$0")
docker run -d --rm --name "$c" --shm-size=1g -v journal-voice-profile:/app/tmp/profiles/journal-voice -e MEET_URL="$url" \
  -e GPT_LIVE="${GPT_LIVE:-1}" -e SAY_TIMES=0 -e MAX_SECONDS="${MAX_SECONDS:-1800}" "$image" join >/dev/null || exit 1
setsid nohup sh "$here/exchange.sh" "$c" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/questions.sh" "$c" 300 >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/states.sh" "$c" "$call" >/dev/null 2>&1 < /dev/null &
echo "call $call: $url (container $c)"

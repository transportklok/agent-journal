#!/bin/sh
# Journal Voice in the Meet of a journal call: the bot joins with the signed-in profile and live voice, and the host serves
# the session offer (with a fresh briefing), the delegated questions and the bot's states for that call. This is the
# command the journal's setting calls.bot_command names: sh agent-journal/voice/meet-bot/host/bot.sh {call} {meet}
# Usage: bot.sh <call> <meet url> [image, journal-voice]; leaves the five running (the fifth keeps the call's log).
# A standby bot, started and waiting before any call, is handed the call when one runs, so the call skips the container's
# cold start; the next standby is started at once after. CALL_OPENED_AT (epoch seconds) times each state from the call.
# bot.sh build: builds the image and tags it journal-voice:latest, the image a call starts when none is named.
# bot.sh standby [image]: starts the standby bot unless one is running.
here=$(dirname "$0")
standby=journal-voice-standby
if [ "$1" = build ]; then
  exec docker build -t "${BUILD_TAG:-journal-voice:latest}" "$here/.."
fi

# The first display number no X server on the host listens on: with --network host the containers share X's sockets.
free_display() {
  n=$1
  while grep -q "/tmp/.X11-unix/X$n\$" /proc/net/unix 2>/dev/null; do n=$((n + 1)); done
  echo "$n"
}

# Builds the bot's image when the host has lost it (a docker clean-up removes an image no container uses).
ensure_image() {
  docker image inspect "$1" >/dev/null 2>&1 && return 0
  case "$1" in *:*) tag=$1 ;; *) tag="$1:latest" ;; esac
  docker build -q -t "$tag" "$here/.." >/dev/null
}

# Starts a bot container named $1 on display $2 with image $3; extra docker options follow.
start_bot() {
  name=$1 display=$2 img=$3
  shift 3
  docker run -d --rm --name "$name" --shm-size=1g -v journal-voice-profile:/app/tmp/profiles/journal-voice "$@" \
    -e MEET_CHROME_PATH=/app/journal-voice/chrome-present.sh -e JOURNAL_URL="${JOURNAL_URL:-http://127.0.0.1:8421}" --network host \
    -e DISPLAY=":$display" -e GPT_LIVE="${GPT_LIVE:-1}" -e SAY_TIMES=0 -e MAX_SECONDS="${MAX_SECONDS:-1800}" "$img" join >/dev/null
}

if [ "$1" = standby ]; then
  docker inspect -f '{{.State.Running}}' "$standby" 2>/dev/null | grep -q true && exit 0
  ensure_image "${2:-journal-voice}" || exit 1
  start_bot "$standby" "$(free_display 900)" "${2:-journal-voice}"
  exit $?
fi

call=${1:?usage: bot.sh <call> <meet url> [image]}
url=${2:?usage: bot.sh <call> <meet url> [image]}
image=${3:-journal-voice}
c="journal-voice-call-$call"
log_dir=${CALL_LOG_DIR:-$HOME/journal-voice-calls}
mkdir -p "$log_dir"
log="$log_dir/call-$call.log"

# Notes why the bot could not start in the call's log and ends the call, so it never waits on a bot that is not coming.
fail() {
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) bot.sh: $1" >> "$log"
  ${JOURNAL:-journal} call state "$call" ended >/dev/null 2>&1
  exit 1
}
handover=$(printf '{"meet":"%s","opened_at":"%s"}' "$url" "${CALL_OPENED_AT:-}")
if docker inspect -f '{{.State.Running}}' "$standby" 2>/dev/null | grep -q true && docker rename "$standby" "$c" 2>/dev/null; then
  printf '%s' "$handover" | docker exec -i "$c" sh -c 'cat > /tmp/handover.tmp && mv /tmp/handover.tmp /tmp/handover.json' 2>> "$log" || fail "could not hand the call to the standby bot"
else
  ensure_image "$image" 2>> "$log" || fail "image $image is missing and could not be built"
  start_bot "$c" "$((100 + call % 800))" "$image" -e MEET_URL="$url" -e CALL_OPENED_AT="${CALL_OPENED_AT:-}" 2>> "$log" || fail "docker run of $image failed"
fi
setsid nohup sh "$here/exchange.sh" "$c" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/questions.sh" "$c" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/keep_log.sh" "$c" "$call" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$here/states.sh" "$c" "$call" >/dev/null 2>&1 < /dev/null &
setsid nohup sh "$0" standby "$image" >/dev/null 2>&1 < /dev/null &
echo "call $call: $url (container $c)"

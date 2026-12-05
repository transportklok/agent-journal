#!/bin/sh
# One Journal Voice call for a call request from the host: the journal gives the request's Meet (created once per request)
# and host/bot.sh starts the bot in it. Usage: call.sh <request> [image, journal-voice].
request=${1:?usage: call.sh <request> [image]}
started=$(${JOURNAL:-journal} call start --request "$request") || exit 1
call=$(printf '%s\n' "$started" | sed -n 's/^call \([0-9]*\): .*/\1/p')
url=$(printf '%s\n' "$started" | sed -n 's/^call [0-9]*: \(https:.*\)/\1/p')
exec sh "$(dirname "$0")/bot.sh" "$call" "$url" "${2:-journal-voice}"

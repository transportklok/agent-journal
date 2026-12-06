#!/bin/sh
# One recorded proof run of Journal Voice (a paid session: run it only with the user's go). The container is kept after it
# ends (no --rm), and its log, roundtrip.json, the events and the bot's voice land in the out folder with the host loops' logs.
# Usage: roundtrip.sh [out folder, ./out/<container>] [image, journal-voice]
here=$(dirname "$0")
c="journal-voice-roundtrip-$(date -u +%Y%m%d-%H%M%S)"
out=${1:-$PWD/out/$c}
mkdir -p "$out"
docker run -d --name "$c" --shm-size=1g -v "$out:/out" -e ASK_JOURNAL_SECONDS="${ASK_JOURNAL_SECONDS:-120}" \
  -e GPT_LIVE_TEST_SECONDS="${GPT_LIVE_TEST_SECONDS:-300}" "${2:-journal-voice}" roundtrip >/dev/null || exit 1
sh "$here/exchange.sh" "$c" 2> "$out/exchange.log" &
sh "$here/questions.sh" "$c" "${ASK_JOURNAL_SECONDS:-120}" 2> "$out/questions.log" &
docker wait "$c" > "$out/exit-code"
docker logs "$c" > "$out/container.log" 2>&1
wait
echo "run $c ended with exit $(cat "$out/exit-code"): $out (container kept: docker logs $c)"

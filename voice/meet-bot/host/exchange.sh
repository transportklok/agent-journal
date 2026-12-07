#!/bin/sh
# Host side of the GPT-Live session: takes the offer the container writes to /gl-io/body.json, posts it to /v1/live/sessions
# with secret 78 handed to curl alone, and puts the SDP answer in /gl-io/answer.sdp of the container. The key never enters
# the container. Each offer's instructions get the journal's briefing (`journal call briefing`, read fresh per session)
# after the fixed briefing.md. Usage: exchange.sh <container>; serves at most EXCHANGE_MAX_OFFERS offers (1), each a
# paid session start, and ends with the container.
c=${1:?usage: exchange.sh <container>}
work=$(mktemp -d)
served=0
while [ "$served" -lt "${EXCHANGE_MAX_OFFERS:-1}" ]; do
  until docker exec "$c" test -s /gl-io/body.json 2>/dev/null; do
    # A stopped container has no session to serve, so the loop ends with it.
    [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || exit 0
    sleep 0.3
  done
  docker exec "$c" sh -c 'cat /gl-io/body.json && rm /gl-io/body.json' > "$work/offer.json"
  served=$((served + 1))
  # A refused or failed briefing (a shell whose journal role may not run it) must never reach the session as its knowledge:
  # the container is told, and no paid session starts.
  if ! ${JOURNAL:-journal} call briefing > "$work/briefing.md" 2> "$work/briefing.err" || ! grep -q '^# Journal briefing' "$work/briefing.md"; then
    why=$(cat "$work/briefing.md" "$work/briefing.err" | head -c 400)
    echo "briefing failed: $why" >&2
    echo "no journal briefing: $why" | docker exec -i "$c" sh -c 'cat > /gl-io/exchange.err'
    exit 1
  fi
  echo "briefing refreshed: $(wc -w < "$work/briefing.md") words, $(wc -c < "$work/briefing.md") characters" >&2
  python3 -c "
import json
body=json.load(open('$work/offer.json'))
body['session']['instructions']+='\n\n'+open('$work/briefing.md').read()
json.dump(body,open('$work/body.json','w'))"
  ${JOURNAL:-journal} secret run 78 --stdin "header = \"Authorization: Bearer {key}\"
header = \"Content-Type: application/json\"
data-binary = \"@$work/body.json\"" -- curl -s -K - https://api.openai.com/v1/live/sessions -o "$work/response.json"
  if python3 -c "
import json,sys
try: r=json.load(open('$work/response.json'))
except (OSError,ValueError): r={'error':{'message':'no readable answer from OpenAI (network or curl failure)'}}
if 'transport' not in r:
    print('exchange failed:',json.dumps(r)[:800],file=sys.stderr)
    open('$work/refused.txt','w').write('OpenAI refused the session: '+str(r.get('error',{}).get('message',json.dumps(r)[:400])))
    sys.exit(1)
open('$work/answer.sdp','w').write(r['transport']['sdp'])
print('session',r.get('session',{}).get('id'))"; then
    docker exec -i "$c" sh -c 'cat > /gl-io/answer.tmp && mv /gl-io/answer.tmp /gl-io/answer.sdp' < "$work/answer.sdp"
  else
    # A refused session (a spent key, a bad offer) is told to the bot at once, which says why instead of waiting for an answer.
    docker exec -i "$c" sh -c 'cat > /gl-io/exchange.err' < "$work/refused.txt"
  fi
done

#!/bin/sh
# Host side of Journal Voice's ask_journal tool: each question the container leaves in /gl-io/questions/<id>.json goes to the
# main agent as a journal message (`journal call ask`), and its reply (`journal call answer`) is put in /gl-io/answers/<id>.txt
# for the bot to speak. Usage: questions.sh <container> [wait seconds, 110]; serves questions until the container stops.
c=${1:?usage: questions.sh <container> [wait seconds]}
wait=${2:-110}
while :; do
  # A stopped container asks nothing more, so the loop ends with it.
  [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || exit 0
  for id in $(docker exec "$c" sh -c 'ls /gl-io/questions 2>/dev/null | sed -n "s/\.json$//p"'); do
    question=$(docker exec "$c" sh -c "cat /gl-io/questions/$id.json && rm /gl-io/questions/$id.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["question"])')
    message=$(${JOURNAL:-journal} call ask "$question" | sed -n 's/^message //p')
    (
      waited=0
      until answer=$(${JOURNAL:-journal} call answer "$message" 2>/dev/null); do
        waited=$((waited + 3))
        [ "$waited" -ge "$wait" ] && exit 0
        sleep 3
      done
      printf '%s\n' "$answer" | docker exec -i "$c" sh -c "mkdir -p /gl-io/answers && cat > /gl-io/answers/$id.tmp && mv /gl-io/answers/$id.tmp /gl-io/answers/$id.txt"
    ) &
  done
  sleep 0.5
done

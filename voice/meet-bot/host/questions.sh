#!/bin/sh
# Host side of Journal Voice's ask_journal tool: each question the container leaves in /gl-io/questions/<id>.json goes to the
# main agent as a journal message (`journal call ask`), and its reply (`journal call answer`) is put in /gl-io/answers/<id>.txt
# for the bot to speak. Usage: questions.sh <container> [wait seconds, 110]; serves questions until the container stops.
c=${1:?usage: questions.sh <container> [wait seconds]}
wait=${2:-110}

# Puts stdin in the container as the answer to question $1, which the bot then speaks.
answered() {
  docker exec -i "$c" sh -c "mkdir -p /gl-io/answers && cat > /gl-io/answers/$1.tmp && mv /gl-io/answers/$1.tmp /gl-io/answers/$1.txt"
}
while :; do
  # A stopped container asks nothing more, so the loop ends with it.
  [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || exit 0
  for id in $(docker exec "$c" sh -c 'ls /gl-io/questions 2>/dev/null | sed -n "s/\.json$//p"'); do
    question=$(docker exec "$c" sh -c "cat /gl-io/questions/$id.json && rm /gl-io/questions/$id.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["question"])')
    message=$(${JOURNAL:-journal} call ask "$question" | sed -n 's/^message //p')
    # A question the journal refused to take is answered at once, so the bot says so instead of waiting in silence.
    if [ -z "$message" ]; then
      echo "questions.sh: the journal took no message for $id" >&2
      echo 'The journal could not take the question right now. Tell the person it did not reach the journal and they can ask again in the chat.' | answered "$id"
      continue
    fi
    (
      waited=0
      until answer=$(${JOURNAL:-journal} call answer "$message" 2>/dev/null); do
        waited=$((waited + 3))
        [ "$waited" -ge "$wait" ] && exit 0
        sleep 3
      done
      printf '%s\n' "$answer" | answered "$id"
    ) &
  done
  sleep 0.5
done

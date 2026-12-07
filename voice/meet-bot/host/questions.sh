#!/bin/sh
# Host side of Journal Voice's ask_journal tool: each question the container leaves in /gl-io/questions/<id>.json goes to the
# main agent as a journal message (`journal call ask`); the journal pushes its reply into /gl-io/answers/<id>.txt for the bot to
# speak, with no polling here. Usage: questions.sh <container>; serves questions until the container stops.
c=${1:?usage: questions.sh <container> }

# Puts stdin in the container as the answer to question $1, which the bot then speaks.
answered() {
  docker exec -i "$c" sh -c "mkdir -p /gl-io/answers && cat > /gl-io/answers/$1.tmp && mv /gl-io/answers/$1.tmp /gl-io/answers/$1.txt"
}
while :; do
  # A stopped container asks nothing more, so the loop ends with it.
  [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || exit 0
  # A listing that fails (the container stopping between the check and the exec) prints docker's error, never question ids.
  # Ten failed listings in a row mean the container is gone even when docker still reports it running.
  if ! ids=$(docker exec "$c" sh -c 'ls /gl-io/questions 2>/dev/null | sed -n "s/\.json$//p"' 2>/dev/null); then
    failed=$((${failed:-0} + 1))
    [ "$failed" -lt 10 ] || exit 0
    sleep 0.5
    continue
  fi
  failed=0
  for id in $ids; do
    case "$id" in *[!A-Za-z0-9_-]*) continue ;; esac
    question=$(docker exec "$c" sh -c "cat /gl-io/questions/$id.json && rm /gl-io/questions/$id.json" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["question"])' 2>/dev/null)
    [ -n "$question" ] || continue
    # The reply is pushed into the container by the journal itself when it is posted (the call's PushCallAnswer listener).
    message=$(${JOURNAL:-journal} call ask "$question" --container "$c" --question-id "$id" | sed -n 's/^message //p')
    # A question the journal refused to take is answered at once, so the bot says so instead of waiting in silence.
    if [ -z "$message" ]; then
      echo "questions.sh: the journal took no message for $id" >&2
      echo 'The journal could not take the question right now. Tell the person it did not reach the journal and they can ask again in the chat.' | answered "$id"
    fi
  done
  sleep 0.5
done

#!/bin/sh
# Host side of the bot's states: each state the bot in the container prints (lobby, admitted, joined, denied, ended,
# login_expired) is recorded on the journal's call with `journal call state`, so the journal sees where the bot stands.
# A bot that stops without a closing state (a join that failed, a container that died) is recorded as ended, so the call
# closes and the next call request starts a new one instead of joining a call nobody is in.
# Usage: states.sh <container> <call>; follows the container until it stops.
c=${1:?usage: states.sh <container> <call>}
call=${2:?usage: states.sh <container> <call>}
last=$(docker logs -f "$c" 2>/dev/null | sed -n 's/^{"state":"\([a-z_]*\)".*/\1/p' | while read -r state; do
  ${JOURNAL:-journal} call state "$call" "$state" >&2
  echo "$state"
done | tail -n 1)
case "$last" in
  ended|denied|login_expired) ;;
  *) ${JOURNAL:-journal} call state "$call" ended ;;
esac

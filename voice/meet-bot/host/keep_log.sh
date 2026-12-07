#!/bin/sh
# Keeps what the bot of a call prints (its states and the paid session's gpt_live events, each timestamped) in a file outside
# its --rm container, so the call can be read back after it ends. Usage: keep_log.sh <container> <call>; follows the container
# until it stops. The file is $CALL_LOG_DIR/call-<call>.log, $HOME/journal-voice-calls without CALL_LOG_DIR.
c=${1:?usage: keep_log.sh <container> <call>}
call=${2:?usage: keep_log.sh <container> <call>}
dir=${CALL_LOG_DIR:-$HOME/journal-voice-calls}
mkdir -p "$dir" || exit 1
exec docker logs -f --timestamps "$c" >> "$dir/call-$call.log" 2>&1

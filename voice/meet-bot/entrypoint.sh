#!/usr/bin/env bash
# Starts the virtual display and the audio graph, then one mode:
#   selftest  proves the audio graph without a meeting (selftest.mjs)
#   gptlive   scripted meeting for GPT-Live over WebRTC; the host's host/exchange.sh does the key-bearing request
#   roundtrip recorded call: spoken overview questions and one question through ask_journal to the main agent
#   join      joins MEET_URL with upstream's MeetBot on the profile in PROFILE_DIR (join.ts)
#   signin    a plain Chrome on the same profile, shown through noVNC on port 6080, to sign in to Google once
# Audio graph: Chrome plays the meeting into the sink meet_in, recorded from meet_in.monitor; the bot speaks into the sink
# voice_out, whose monitor is the source voice_mic that Chrome uses as its microphone. The two paths never meet.
set -euo pipefail

mkdir -p "$XDG_RUNTIME_DIR" /var/run/pulse /var/lib/pulse "$PROFILE_DIR" "$OUT_DIR"
chmod 700 "$XDG_RUNTIME_DIR"

Xvfb "$DISPLAY" -screen 0 1366x768x24 -ac +extension RANDR >/tmp/xvfb.log 2>&1 &
pulseaudio --system --daemonize=yes --disallow-exit --exit-idle-time=-1 --log-target=stderr -n \
  -L "module-native-protocol-unix auth-anonymous=1 socket=/var/run/pulse/native" \
  -L "module-null-sink sink_name=meet_in sink_properties=device.description=Journal_Voice_Speaker" \
  -L "module-null-sink sink_name=voice_out sink_properties=device.description=Journal_Voice_Output" \
  -L "module-virtual-source master=voice_out.monitor source_name=voice_mic source_properties=device.description=Journal_Voice_Microphone"
for _ in $(seq 1 40); do pactl info >/dev/null 2>&1 && break; sleep 0.25; done
pactl set-default-sink meet_in
pactl set-default-source voice_mic

# The first stream into a cold sink is lost, so each sink first carries a second of silence.
for sink in meet_in voice_out; do
  head -c 96000 /dev/zero | pacat --playback --device="$sink" --format=s16le --rate=48000 --channels=1
done

case "${1:-join}" in
  selftest)
    exec node --import tsx /app/journal-voice/selftest.mjs
    ;;
  gptlive)
    exec node /app/journal-voice/gpt-live-selftest.mjs
    ;;
  roundtrip)
    exec node /app/journal-voice/gpt-live-roundtrip.mjs
    ;;
  join)
    exec node --import tsx /app/journal-voice/join.ts
    ;;
  signin)
    # With VNC_PASSWORD the noVNC page asks for it; without, the page relies on the basic auth of the edge in front of it.
    if [ -n "${VNC_PASSWORD:-}" ]; then
      x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vnc.pass >/dev/null
      vnc_auth="-rfbauth /tmp/vnc.pass"
    else
      vnc_auth="-nopw"
    fi
    x11vnc -display "$DISPLAY" $vnc_auth -rfbport 5900 -localhost -forever -shared -quiet &
    websockify --web /usr/share/novnc 6080 localhost:5900 &
    rm -f "$PROFILE_DIR"/Singleton{Lock,Socket,Cookie}
    exec google-chrome --no-sandbox --no-first-run --user-data-dir="$PROFILE_DIR" --start-maximized \
      https://accounts.google.com/
    ;;
  *)
    echo "unknown mode $1: selftest, gptlive, roundtrip, join or signin" >&2
    exit 2
    ;;
esac

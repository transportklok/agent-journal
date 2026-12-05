# Journal Voice's Google Meet bot: Chrome on a virtual display (Xvfb) with a virtual microphone and speaker (PulseAudio),
# joining with the join and media code of github.com/RichardQuiros/google-meet-bot (MIT, Richard Quiros) at the pinned
# commit below; its licence is kept at /app/LICENSE and in THIRD_PARTY_LICENSE beside this file.
FROM node:22-bookworm-slim

ARG UPSTREAM_COMMIT=e7bc37e95454ce53cb77295ddfc53bfa4635ad87
ARG UPSTREAM_SHA256=c62f27418085fd66ca6511ab0bef691d464ca12fe78bfbab6cad45e65f2d7e6e

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:99 \
    PULSE_SERVER=unix:/var/run/pulse/native \
    XDG_RUNTIME_DIR=/tmp/runtime-voice \
    MEET_CHROME_CHANNEL=chrome \
    PROFILE_DIR=/app/tmp/profiles/journal-voice \
    OUT_DIR=/out

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg xvfb pulseaudio pulseaudio-utils espeak-ng x11vnc novnc websockify \
      fonts-liberation fonts-noto-color-emoji \
 && curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" \
      > /etc/apt/sources.list.d/google-chrome.list \
 && apt-get update && apt-get install -y --no-install-recommends google-chrome-stable \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Upstream's meet-bot at the pinned commit, checked against its hash. The bot reads the page that upstream keeps private,
# so that one field is made protected, and its Chrome launches get the autoplay flag, without which Meet's AudioContext
# never starts and the bot hears nothing; the build fails if upstream's lines are not there.
RUN curl -fsSL -o /tmp/upstream.tgz "https://codeload.github.com/RichardQuiros/google-meet-bot/tar.gz/${UPSTREAM_COMMIT}" \
 && echo "${UPSTREAM_SHA256}  /tmp/upstream.tgz" | sha256sum -c - \
 && top="google-meet-bot-${UPSTREAM_COMMIT}" \
 && tar -xzf /tmp/upstream.tgz --strip-components=1 "$top/LICENSE" \
 && tar -xzf /tmp/upstream.tgz --strip-components=2 \
      "$top/meet-bot/src" "$top/meet-bot/package.json" "$top/meet-bot/package-lock.json" "$top/meet-bot/tsconfig.json" \
 && rm /tmp/upstream.tgz \
 && sed -i 's/^  private page?: Page;$/  protected page?: Page;/' src/bot/MeetBot.ts \
 && grep -q '^  protected page?: Page;$' src/bot/MeetBot.ts \
 && sed -i "s/^          '--auto-accept-camera-and-microphone-capture'$/&,\n          '--autoplay-policy=no-user-gesture-required'/" src/bot/MeetBot.ts \
 && test "$(grep -c "^          '--autoplay-policy=no-user-gesture-required'$" src/bot/MeetBot.ts)" = 2 \
 && npm ci --no-audit --no-fund

COPY journal-voice ./journal-voice
COPY entrypoint.sh /usr/local/bin/journal-voice
RUN chmod +x /usr/local/bin/journal-voice

EXPOSE 6080
ENTRYPOINT ["/usr/local/bin/journal-voice"]
CMD ["join"]

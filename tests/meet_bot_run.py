# Starts node's test runner on voice/meet-bot, so it is not in the default run: python3 -m pytest tests/meet_bot_run.py.
import os
import re
import subprocess
from pathlib import Path

BOT = Path(__file__).resolve().parents[1] / "voice" / "meet-bot"


def test_the_states_and_audio_levels_of_the_meet_bot_pass_their_node_tests():
    result = subprocess.run(["node", "--test", str(BOT / "journal-voice" / "journal-voice.test.mjs")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_upstream_bot_is_pinned_to_a_commit_and_hash_and_its_licence_is_kept():
    dockerfile = (BOT / "Dockerfile").read_text()
    assert re.search(r"^ARG UPSTREAM_COMMIT=[0-9a-f]{40}$", dockerfile, re.M)
    assert re.search(r"^ARG UPSTREAM_SHA256=[0-9a-f]{64}$", dockerfile, re.M)
    assert 'sha256sum -c -' in dockerfile and '"$top/LICENSE"' in dockerfile
    assert "Copyright (c) 2026 Richard Quiros" in (BOT / "THIRD_PARTY_LICENSE").read_text()


def test_both_upstream_chrome_launches_get_the_autoplay_flag_and_the_selftest_proves_chrome_is_heard():
    launch = "        args: [\n          '--no-sandbox',\n          '--auto-accept-camera-and-microphone-capture'\n        ],\n"
    patch = re.search(r'sed -i "(s/[^"]*autoplay[^"]*)" src/bot/MeetBot.ts', (BOT / "Dockerfile").read_text()).group(1)
    patched = subprocess.run(["sed", patch], input=launch * 2, capture_output=True, text=True, check=True).stdout
    flagged = "          '--auto-accept-camera-and-microphone-capture',\n          '--autoplay-policy=no-user-gesture-required'\n        ],"
    assert patched.count(flagged) == 2
    assert "node --import tsx /app/journal-voice/selftest.mjs" in (BOT / "entrypoint.sh").read_text()
    selftest = (BOT / "journal-voice" / "selftest.mjs").read_text()
    assert "bot['launchChromePersistentContext']()" in selftest
    assert "meet_chrome_audio_reaches_what_the_bot_hears: chrome['meet_in.monitor'] > HEARD_DB" in selftest


def test_the_bot_speaks_into_one_sink_and_hears_another_so_it_never_hears_itself():
    entrypoint = (BOT / "entrypoint.sh").read_text()
    assert re.search(r"-L \"module-(remap|virtual)-source master=voice_out\.monitor source_name=voice_mic ", entrypoint)
    assert "pactl set-default-sink meet_in" in entrypoint and "pactl set-default-source voice_mic" in entrypoint
    join = (BOT / "journal-voice" / "join.ts").read_text()
    assert "'--device=meet_in.monitor'" in join and "'--device=voice_out'" in join


def test_the_host_loops_end_once_their_container_has_stopped(tmp_path):
    docker = tmp_path / "docker"
    docker.write_text('#!/bin/sh\n[ "$1" = inspect ] && echo false\nexit 1\n')
    docker.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    for script in ("exchange.sh", "questions.sh"):
        result = subprocess.run(["sh", str(BOT / "host" / script), "journal-voice-gone"], env=env, capture_output=True, text=True, timeout=10)
        assert result.returncode == 0, script + result.stderr


def test_the_exchange_starts_at_most_one_paid_session_per_container(tmp_path):
    calls = tmp_path / "secret-runs"
    (tmp_path / "docker").write_text(
        '#!/bin/sh\n'
        'case "$1 $3 $4" in\n'
        '  "inspect"*) echo true ;;\n'
        '  "exec test -s") exit 0 ;;\n'
        '  "exec sh -c") echo \'{"session":{"instructions":"x"}}\' ;;\n'
        'esac\n'
        'exit 0\n'
    )
    (tmp_path / "journal").write_text(f'#!/bin/sh\n[ "$1" = secret ] && echo run >> "{calls}"\n[ "$1" = call ] && echo briefing\nexit 0\n')
    for stub in ("docker", "journal"):
        (tmp_path / stub).chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    result = subprocess.run(["sh", str(BOT / "host" / "exchange.sh"), "journal-voice-busy"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert calls.read_text().splitlines() == ["run"]


def test_every_paid_session_is_gated_capped_and_hung_up():
    voice = BOT / "journal-voice"
    join = (voice / "join.ts").read_text()
    assert "attendance.othersPresent() && !live.isOpen()) await live.open();" in join
    assert join.count("startGptLive(") == 1 and "new LiveSession(" in join
    assert "stopOnEveryExit(" in join
    for script in ("gpt-live-selftest.mjs", "gpt-live-roundtrip.mjs"):
        text = (voice / script).read_text()
        assert text.index("stopOnEveryExit(") < text.index("startGptLive("), script
    peer = (voice / "gpt-live-peer.mjs").read_text()
    stop = peer[peer.index("async function stop()"):]
    assert stop.index("window.pc.close()") < stop.index("browser.close()")
    assert "if (!tools.take())" in peer

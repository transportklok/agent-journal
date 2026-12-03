# Starts node's test runner on voice/meet-bot, so it is not in the default run: python3 -m pytest tests/meet_bot_run.py.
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


def test_the_bot_speaks_into_one_sink_and_hears_another_so_it_never_hears_itself():
    entrypoint = (BOT / "entrypoint.sh").read_text()
    assert "module-remap-source master=voice_out.monitor source_name=voice_mic" in entrypoint
    assert "pactl set-default-sink meet_in" in entrypoint and "pactl set-default-source voice_mic" in entrypoint
    join = (BOT / "journal-voice" / "join.ts").read_text()
    assert "'--device=meet_in.monitor'" in join and "'--device=voice_out'" in join

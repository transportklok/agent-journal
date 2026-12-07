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
    (tmp_path / "journal").write_text(f'#!/bin/sh\n[ "$1" = secret ] && echo run >> "{calls}"\n[ "$1" = call ] && echo "# Journal briefing"\nexit 0\n')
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
    assert "await answerToolCall(done.item, { ioDir, tools," in peer
    assert "if (!tools.take())" in (voice / "delegation.mjs").read_text()


REFUSAL = "a worker may not run journal call {verb}: WorkerHelper names the verbs it runs"


def host_stubs(tmp_path, docker: str, journal: str) -> dict:
    for name, text in (("docker", docker), ("journal", journal)):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    return {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}


def test_the_exchange_starts_no_paid_session_and_tells_the_bot_when_the_journal_refuses_the_briefing(tmp_path):
    calls, told = tmp_path / "secret-runs", tmp_path / "exchange.err"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     'case "$1 $2 $3 $4" in\n'
                     '  "inspect"*) echo true ;;\n'
                     '  "exec "*" test -s") exit 0 ;;\n'
                     '  "exec -i "*) cat > "' + str(told) + '" ;;\n'
                     '  "exec "*) echo \'{"session":{"instructions":"x"}}\' ;;\n'
                     'esac\nexit 0\n',
                     f'#!/bin/sh\n[ "$1" = secret ] && echo run >> "{calls}"\n[ "$1" = call ] && echo "{REFUSAL.format(verb="briefing")}" && exit 1\nexit 0\n')
    result = subprocess.run(["sh", str(BOT / "host" / "exchange.sh"), "journal-voice-refused"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    assert not calls.exists()
    assert "no journal briefing: a worker may not run journal call briefing" in told.read_text()
    assert "briefing failed" in result.stderr


def test_a_question_the_journal_refuses_is_answered_at_once_so_the_bot_is_never_silent(tmp_path):
    answer, runs = tmp_path / "answer.txt", tmp_path / "runs"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     'case "$1 $2" in\n'
                     '  "inspect"*) echo x >> "' + str(runs) + '"; [ "$(wc -l < "' + str(runs) + '")" -le 1 ] && echo true || echo false ;;\n'
                     '  "exec -i") cat > "' + str(answer) + '" ;;\n'
                     '  "exec "*) case "$5" in ls*) echo call_1 ;; *) echo \'{"id":"call_1","question":"What is in hand?"}\' ;; esac ;;\n'
                     'esac\nexit 0\n',
                     f'#!/bin/sh\n[ "$1 $2" = "call ask" ] && echo "{REFUSAL.format(verb="ask")}" && exit 1\nexit 0\n')
    result = subprocess.run(["sh", str(BOT / "host" / "questions.sh"), "journal-voice-asking", "30"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert answer.read_text().startswith("The journal could not take the question right now.")
    assert "the journal took no message for call_1" in result.stderr


def test_a_proof_run_keeps_its_container_and_logs():
    roundtrip = (BOT / "host" / "roundtrip.sh").read_text()
    assert "docker run -d --name" in roundtrip and "--rm" not in roundtrip.split("docker run", 1)[1].split("\n", 2)[0]
    assert 'docker logs "$c" > "$out/container.log"' in roundtrip
    text = (BOT / "journal-voice" / "gpt-live-roundtrip.mjs").read_text()
    stop = text[text.index("stopOnEveryExit(async"):text.index("startGptLive(")]
    assert "await writeReport(reason);" in stop


def test_the_log_of_a_call_is_kept_outside_its_container_with_the_states_and_session_events(tmp_path):
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n[ "$1" = logs ] && printf \'%s\\n\' \'2026-12-06T11:42:41Z {"state":"joined"}\' \'2026-12-06T11:42:46Z {"gpt_live":"started"}\'\nexit 0\n',
                     "#!/bin/sh\nexit 0\n")
    logs = tmp_path / "logs"
    result = subprocess.run(["sh", str(BOT / "host" / "keep_log.sh"), "journal-voice-call-9", "9"], env={**env, "CALL_LOG_DIR": str(logs)}, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    kept = (logs / "call-9.log").read_text()
    assert '{"state":"joined"}' in kept and '{"gpt_live":"started"}' in kept
    assert "keep_log.sh" in (BOT / "host" / "bot.sh").read_text()


def bot_host(tmp_path, standby_running: bool) -> tuple[dict, Path]:
    log = tmp_path / "docker-calls"
    running = "true" if standby_running else "false"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     f'echo "$*" >> "{log}"\n'
                     f'[ "$1" = inspect ] && {{ [ "$4" = journal-voice-standby ] && echo {running} || echo false; }}\n'
                     '[ "$1" = exec ] && cat > /dev/null\n'
                     'exit 0\n',
                     "#!/bin/sh\nexit 0\n")
    return {**env, "CALL_OPENED_AT": "1796572079.500", "CALL_LOG_DIR": str(tmp_path / "logs")}, log


def test_a_call_takes_over_the_waiting_standby_bot_and_hands_it_the_meet_and_the_moment_the_call_opened(tmp_path):
    env, log = bot_host(tmp_path, standby_running=True)
    result = subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "7", "https://meet.google.com/abc-defg-hij"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    calls = log.read_text().splitlines()
    assert "rename journal-voice-standby journal-voice-call-7" in calls
    assert any(line.startswith("exec -i journal-voice-call-7 sh -c") and "/tmp/handover.json" in line for line in calls)
    assert not any(line.startswith("run ") and "journal-voice-call-7" in line for line in calls)


def test_a_call_with_no_standby_bot_starts_one_cold_with_its_meet_and_the_moment_the_call_opened(tmp_path):
    env, log = bot_host(tmp_path, standby_running=False)
    result = subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "7", "https://meet.google.com/abc-defg-hij"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    cold = next(line for line in log.read_text().splitlines() if line.startswith("run ") and "journal-voice-call-7" in line)
    assert "MEET_URL=https://meet.google.com/abc-defg-hij" in cold and "CALL_OPENED_AT=1796572079.500" in cold and "DISPLAY=:107" in cold
    assert "rename" not in log.read_text()


def test_the_standby_bot_starts_waiting_for_a_call_on_a_display_of_its_own_and_only_once(tmp_path):
    env, log = bot_host(tmp_path, standby_running=False)
    assert subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "standby"], env=env, capture_output=True, text=True, timeout=10).returncode == 0
    started = next(line for line in log.read_text().splitlines() if line.startswith("run "))
    assert "--name journal-voice-standby" in started and "MEET_URL" not in started and re.search(r"DISPLAY=:9\d\d", started)
    (tmp_path / "again").mkdir()
    env, log = bot_host(tmp_path / "again", standby_running=True)
    assert subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "standby"], env=env, capture_output=True, text=True, timeout=10).returncode == 0
    assert not any(line.startswith("run ") for line in log.read_text().splitlines())


def test_a_bot_that_stops_without_a_closing_state_closes_its_call_and_one_that_ended_is_not_closed_twice(tmp_path):
    for printed, expected in (('{"upstream_status":"failed"}', ["call state 9 ended"]),
                              ('{"state":"joined"}\n{"state":"ended"}', ["call state 9 joined", "call state 9 ended"])):
        recorded = tmp_path / "journal-calls"
        recorded.unlink(missing_ok=True)
        env = host_stubs(tmp_path, f"#!/bin/sh\n[ \"$1\" = logs ] && printf '%s\\n' '{printed}'\nexit 0\n", f'#!/bin/sh\necho "$*" >> "{recorded}"\n')
        result = subprocess.run(["sh", str(BOT / "host" / "states.sh"), "journal-voice-call-9", "9"], env=env, capture_output=True, text=True, timeout=10)
        assert result.returncode == 0, result.stderr
        assert recorded.read_text().splitlines() == expected


def test_the_bot_goes_straight_to_the_meet_and_logs_each_state_with_its_seconds_since_the_call_opened():
    join = (BOT / "journal-voice" / "join.ts").read_text()
    assert "protected async warmupGoogle(): Promise<void> {}" in join
    assert "await this.page?.waitForTimeout(Math.min(minMs, 1500));" in join
    assert "/net::ERR_/.test(bot.record.error ?? '')) await bot.join(" in join
    assert "since_call_s: secondsSinceCall(call.openedAt, at)" in join


def test_a_call_on_a_host_that_lost_the_bot_image_builds_it_before_starting_the_bot(tmp_path):
    log = tmp_path / "docker-calls"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     f'echo "$*" >> "{log}"\n'
                     '[ "$1 $2" = "image inspect" ] && exit 1\n'
                     '[ "$1" = inspect ] && echo false\n'
                     'exit 0\n',
                     "#!/bin/sh\nexit 0\n")
    result = subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "7", "https://meet.google.com/abc-defg-hij"], env={**env, "CALL_LOG_DIR": str(tmp_path / "logs")}, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    calls = log.read_text().splitlines()
    built = next(i for i, line in enumerate(calls) if line.startswith("build ") and "journal-voice:latest" in line)
    started = next(i for i, line in enumerate(calls) if line.startswith("run ") and "journal-voice-call-7" in line)
    assert built < started


def test_a_bot_that_cannot_start_says_why_in_the_call_log_and_ends_the_call(tmp_path):
    recorded = tmp_path / "journal-calls"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     '[ "$1" = inspect ] && echo false\n'
                     '[ "$1" = run ] && echo "Unable to find image journal-voice:latest locally" >&2 && exit 125\n'
                     'exit 0\n',
                     f'#!/bin/sh\necho "$*" >> "{recorded}"\n')
    logs = tmp_path / "logs"
    result = subprocess.run(["sh", str(BOT / "host" / "bot.sh"), "7", "https://meet.google.com/abc-defg-hij"], env={**env, "CALL_LOG_DIR": str(logs)}, capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    kept = (logs / "call-7.log").read_text()
    assert "Unable to find image journal-voice:latest locally" in kept and "bot.sh: docker run of journal-voice failed" in kept
    assert recorded.read_text().splitlines() == ["call state 7 ended"]


def test_a_container_stopping_while_its_questions_are_listed_sends_the_journal_no_question(tmp_path):
    runs, asked = tmp_path / "runs", tmp_path / "asked"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     'case "$1" in\n'
                     '  inspect) echo x >> "' + str(runs) + '"; [ "$(wc -l < "' + str(runs) + '")" -le 2 ] && echo true || echo false ;;\n'
                     '  exec) echo "OCI runtime exec failed: cannot exec in a stopped state"; exit 126 ;;\n'
                     'esac\nexit 0\n',
                     f'#!/bin/sh\necho "$*" >> "{asked}"\necho "message 1"\n')
    result = subprocess.run(["sh", str(BOT / "host" / "questions.sh"), "journal-voice-stopping"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert not asked.exists()


def test_the_question_relay_stops_once_its_container_cannot_be_reached_though_docker_reports_it_running(tmp_path):
    asked = tmp_path / "asked"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     'case "$1" in\n'
                     '  inspect) echo true ;;\n'
                     '  exec) echo "Error response from daemon: container is not running"; exit 1 ;;\n'
                     'esac\nexit 0\n',
                     f'#!/bin/sh\necho "$*" >> "{asked}"\n')
    result = subprocess.run(["sh", str(BOT / "host" / "questions.sh"), "journal-voice-gone-but-listed"], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert not asked.exists()


def test_a_session_openai_refuses_is_told_to_the_bot_at_once_with_openais_reason(tmp_path):
    told = tmp_path / "exchange.err"
    env = host_stubs(tmp_path,
                     '#!/bin/sh\n'
                     'case "$*" in\n'
                     '  "inspect"*) echo true ;;\n'
                     '  "exec "*" test -s "*) exit 0 ;;\n'
                     '  "exec -i "*"exchange.err"*) cat > "' + str(told) + '" ;;\n'
                     '  "exec "*) echo \'{"session":{"instructions":"x"}}\' ;;\n'
                     'esac\nexit 0\n',
                     '#!/bin/sh\n'
                     '[ "$1 $2" = "call briefing" ] && echo "# Journal briefing" && exit 0\n'
                     'while [ "$#" -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done\n'
                     'echo \'{"error":{"message":"Your API key has reached its configured spend limit.","code":"api_key_spend_limit_exceeded"}}\' > "$out"\n')
    result = subprocess.run(["sh", str(BOT / "host" / "exchange.sh"), "journal-voice-spent"], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert told.read_text() == "OpenAI refused the session: Your API key has reached its configured spend limit."
    assert "exchange failed" in result.stderr
    assert '"$here/exchange.sh" "$c" >> "$log" 2>&1' in (BOT / "host" / "bot.sh").read_text()

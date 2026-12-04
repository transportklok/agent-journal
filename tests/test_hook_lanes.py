"""Hooks are answered first: the viewer's reads yield to them and share a few slots, and its busiest lists are answered once for every request that asks at the same time."""

import hashlib
import json
import threading
import time
from types import SimpleNamespace
from urllib.request import Request as HttpRequest, urlopen

from journal.db.row_cache import RowCache
from journal.http.support.answer_cache import AnswerCache
from journal.support.request_lanes import HOOK_YIELD_SECONDS, VIEWER_SLOTS, RequestLanes
from journal.support.response import Response
from tests.test_server import boot, call, server  # noqa: F401

# the most a hook may take while checks and the dashboard keep the server busy
HOOK_BUDGET_SECONDS = 2.0
DASHBOARD_LISTS = ("/journal/agents", "/journal/messages", "/journal/test_turns")


def test_a_viewers_read_waits_for_the_hook_in_flight_and_a_hook_never_waits():
    lanes, started = RequestLanes(), []
    with lanes.hook():
        reader = threading.Thread(target=lambda: read(lanes, started))
        reader.start()
        time.sleep(0.2)
        assert started == [], "a viewer's read waits while a hook is answered"
        ended = time.monotonic()
    reader.join(HOOK_YIELD_SECONDS)
    assert started and started[0] >= ended, "it starts once the hook is answered"


def read(lanes: RequestLanes, started: list) -> None:
    with lanes.viewer():
        started.append(time.monotonic())


def test_a_viewers_read_starts_beside_a_long_hook_once_it_has_yielded_long_enough():
    lanes = RequestLanes()
    with lanes.hook():
        began = time.monotonic()
        with lanes.viewer():
            waited = time.monotonic() - began
    assert HOOK_YIELD_SECONDS - 0.05 <= waited < HOOK_YIELD_SECONDS + 1.0, waited


def test_no_more_viewers_reads_run_at_once_than_there_are_slots_and_a_hook_still_enters():
    lanes, release, most = RequestLanes(), threading.Event(), []

    def read() -> None:
        with lanes.viewer():
            most.append(lanes.viewers_running())
            release.wait(5)

    readers = [threading.Thread(target=read) for _ in range(VIEWER_SLOTS + 3)]
    for reader in readers:
        reader.start()
    time.sleep(0.3)
    assert lanes.viewers_running() == VIEWER_SLOTS
    began = time.monotonic()
    with lanes.hook():
        assert time.monotonic() - began < 0.1, "a hook enters at once with every viewer slot taken"
    release.set()
    for reader in readers:
        reader.join(5)
    assert max(most) == VIEWER_SLOTS and lanes.viewers_running() == 0


def test_a_list_is_answered_again_from_memory_until_its_table_is_written():
    versions = RowCache()
    answers, worked = AnswerCache(SimpleNamespace(cache=versions)), []

    def work() -> Response:
        worked.append(1)
        return Response.json({"rows": len(worked)})

    first = answers.answer(("/journal/messages",), ("messages",), work)
    assert answers.answer(("/journal/messages",), ("messages",), work) is first and len(worked) == 1
    versions.changed("messages")
    assert answers.answer(("/journal/messages",), ("messages",), work).body == {"rows": 2}


def test_requests_for_the_same_list_at_the_same_time_share_one_reading():
    answers, worked, gate = AnswerCache(SimpleNamespace(cache=RowCache())), [], threading.Event()

    def work() -> Response:
        worked.append(1)
        gate.wait(5)
        return Response.json({"rows": 1})

    got = []
    readers = [threading.Thread(target=lambda: got.append(answers.answer(("/journal/agents",), ("agents",), work))) for _ in range(6)]
    for reader in readers:
        reader.start()
    time.sleep(0.2)
    gate.set()
    for reader in readers:
        reader.join(5)
    assert len(worked) == 1 and len(got) == 6 and all(answer is got[0] for answer in got)


def test_hooks_stay_under_two_seconds_while_checks_and_the_dashboard_keep_the_server_busy(server):  # noqa: F811
    call(server, "POST", "/hooks/claude", {"hook_event_name": "SessionStart", "session_id": "loaded", "source": "startup"})
    stop = threading.Event()

    # a check is a process of its own, so it takes the machine's cores and never the server's interpreter lock: hashing a large buffer does the same
    def check() -> None:
        block = bytes(8 * 1024 * 1024)
        while not stop.is_set():
            hashlib.sha256(block).digest()

    def dashboard(path: str) -> None:
        while not stop.is_set():
            request = HttpRequest(f"http://127.0.0.1:{server.port}{path}", headers={"X-Journal-Env": "main"})
            with urlopen(request, timeout=60) as reply:
                json.loads(reply.read())

    load = [threading.Thread(target=check, daemon=True) for _ in range(3)]
    load += [threading.Thread(target=dashboard, args=(path,), daemon=True) for path in DASHBOARD_LISTS for _ in range(4)]
    for thread in load:
        thread.start()
    timings = []
    try:
        time.sleep(0.5)
        for number in range(20):
            began = time.monotonic()
            status, _ = call(server, "POST", "/hooks/claude", {"hook_event_name": "PreToolUse", "session_id": "loaded", "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": f"t-{number}"})
            timings.append(time.monotonic() - began)
            assert status in (200, 409), "a hook is answered, allowed or refused"
    finally:
        stop.set()
        for thread in load:
            thread.join(10)
    assert max(timings) < HOOK_BUDGET_SECONDS, f"slowest hook {max(timings):.2f}s of {[round(t, 2) for t in timings]}"

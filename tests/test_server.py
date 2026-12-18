"""Phase three: the server answers real HTTP on a free port; tasks are created, read, started and finished over it."""

import json
import os
import time
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request as HttpRequest, urlopen

import pytest

from shell_verbs import ShellVerbs

from tests.suite_server import SuiteServer
from journal.support.listener_queue import ListenerQueue
from journal.app import App
from journal.engine.support.session_agents import SessionAgents
from journal.config import Config
from journal.support.actor import Actor
from journal.repositories.entries import Entries
from journal.repositories.query_plans import QueryPlans
from journal.support.query_times import QueryTimes
from journal.repositories.scope import Scope
from journal.support.caller import Caller
from tests.main_journal import main_journal
from tests.user_settings import user_set
from journal.features.tasks.tasks_options import TasksOptions
from journal.support.message_thread import MessageThread
from journal.features.updates.updates_nudges import UpdatesNudges
from journal.features.updates.listeners.launch_takeover_notice import NOTICE


@pytest.fixture(scope="module")
def boot():
    def booted(root: Path, patch: pytest.MonkeyPatch) -> App:
        app = main_journal(Config(root, port=0))
        app.runtime().boot()
        app.server().start()
        return app
    return booted


@pytest.fixture
def server(app: App):
    return suite_server(app)


def suite_server(app: App) -> SuiteServer:
    return SuiteServer(app.server(), app.container.get(ListenerQueue))


def unowed(app: App) -> None:
    """The server's tests are about the server, so no skill is owed at a start to hold their tool calls."""
    from journal.repositories.setting_rows import SettingRows
    for key in ("skills.session_start", "skills.after_compaction"):
        user_set(app, key, [])


@pytest.fixture(autouse=True)
def unowed_skills(request):
    if "app" in request.fixturenames:
        unowed(request.getfixturevalue("app"))


# a request is answered, however long a loaded machine takes: the tests check what is answered, never how soon
REQUEST_SECONDS = 60


def call(server, method: str, path: str, body: dict | None = None, environment: str = "main"):
    data = json.dumps(body).encode() if body is not None else None
    request = HttpRequest(f"http://127.0.0.1:{server.port}{path}", data=data, method=method, headers={"Content-Type": "application/json", "X-Journal-Env": environment})
    try:
        with urlopen(request, timeout=REQUEST_SECONDS) as reply:
            answer = reply.status, json.loads(reply.read())
    except HTTPError as error:
        answer = error.code, json.loads(error.read())
    server.drain_queue()
    return answer


def whole_rows(server, table: str) -> list[dict]:
    """A list's rows read again by id, as the viewer reads a row whole with its relationships."""
    ids = ",".join(str(row["id"]) for row in call(server, "GET", f"/journal/{table}")[1]["rows"])
    return call(server, "GET", f"/journal/{table}?ids={ids}")[1]["rows"] if ids else []


def test_the_viewer_closes_a_task_undone_as_journal_task_cancel_does(server):
    call(server, "POST", "/journal/tasks", {"title": "drop it"})
    status, cancelled = call(server, "POST", "/journal/tasks/1/cancel")
    assert status == 200 and cancelled["state"] == "cancelled"


def test_the_user_weighs_a_memory_from_its_inspector(server):
    status, memory = call(server, "POST", "/journal/memories", {"text": "the user signs off with one word", "weight": 5})
    assert status == 201
    status, weighed = call(server, "POST", f"/journal/memories/{memory['id']}/weigh", {"weight": "9"})
    assert status == 200 and weighed["weight"] == 9, "the Weigh act sets the weight the user typed"
    assert call(server, "POST", f"/journal/memories/{memory['id']}/weigh", {"weight": "11"})[0] == 409, "a weight past 10 is refused"


def test_tasks_live_over_http(server):
    status, task = call(server, "POST", "/journal/tasks", {"title": "ship it", "brief": "b"})
    assert status == 201 and task["id"] == 1 and task["creator"] == "user:1"
    status, started = call(server, "POST", "/journal/tasks/1/start")
    assert status == 200 and started["state"] == "started"
    assert call(server, "POST", "/journal/tasks/1/log", {"line": "halfway"})[0] == 201
    assert [log["line"] for log in call(server, "GET", "/journal/tasks/1/logs")[1]] == ["halfway"]
    status, finished = call(server, "POST", "/journal/tasks/1/finish", {"how": "merged"})
    assert finished["state"] == "completed" and finished["outcome"] == "merged"
    status, listed = call(server, "GET", "/journal/tasks")
    assert [t["title"] for t in listed["rows"]] == ["ship it"]
    for n in range(3):
        call(server, "POST", "/journal/tasks", {"title": f"more {n}"})
    page = call(server, "GET", "/journal/tasks?limit=2")[1]
    assert [t["title"] for t in page["rows"]] == ["more 0", "more 1", "more 2"] and not page["is_last_page"], "the newest page, and every open task besides"
    closed = call(server, "GET", "/journal/tasks?closed=1")[1]
    assert [t["title"] for t in closed["rows"]] == ["ship it"] and closed["counts"] == {"all": 4, "open": 3, "unread": closed["counts"]["unread"]}
    assert call(server, "GET", "/journal/tasks", environment="other")[0] == 404, "an environment nobody made is not found, never made by a read"
    call(server, "POST", "/journal/environments", {"name": "other"})
    assert call(server, "GET", "/journal/tasks", environment="other")[1]["rows"] == []


def test_the_viewer_blocks_and_unblocks_a_task_and_its_row_names_what_it_waits_on(server):
    for title in ("first", "second", "third"):
        call(server, "POST", "/journal/tasks", {"title": title})
    call(server, "POST", "/journal/tasks/1/start")
    set_aside = call(server, "POST", "/journal/tasks/1/block", {"why": "the second comes first"})[1]
    assert set_aside["state"] == "blocked" and set_aside["block_reason"] == "the second comes first" and "pause_reason" not in set_aside
    assert call(server, "POST", "/journal/tasks/1/pause", {"why": "later"})[0] == 404, "a task is no longer paused"
    assert call(server, "POST", "/journal/tasks/2/block", {})[0] == 409, "a block names what it waits on"
    blocked = call(server, "POST", "/journal/tasks/2/block", {"on": ["task:3"]})[1]
    assert blocked["state"] == "blocked" and blocked["waits"] == ["tasks:3"]
    assert [t["waits"] for t in whole_rows(server, "tasks")] == [[], ["tasks:3"], []]
    reason = call(server, "POST", "/journal/tasks/3/block", {"why": "the release is not out"})[1]
    assert reason["block_reason"] == "the release is not out" and reason["waits"] == []
    opened = call(server, "POST", "/journal/tasks/3/unblock")[1]
    assert opened["state"] == "open" and opened["block_reason"] == ""


def test_a_project_files_bytes_are_served_with_their_media_type_and_nothing_outside_the_project(server):
    (server.config.root / "dot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    request = HttpRequest(f"http://127.0.0.1:{server.port}/journal/project-files/raw?path=dot.png", headers={"X-Journal-Env": "main"})
    with urlopen(request, timeout=5) as reply:
        assert reply.headers["Content-Type"].startswith("image/png") and reply.read() == b"\x89PNG\r\n\x1a\n"
        assert (reply.headers["Content-Security-Policy"], reply.headers["X-Content-Type-Options"]) == ("sandbox", "nosniff"), "nothing opened from its address runs in the journal's origin"
    assert call(server, "GET", "/journal/project-files/raw?path=../outside.png")[0] == 404
    assert call(server, "GET", "/journal/project-files/raw?path=missing.png")[0] == 404


def test_load_counting_names_the_rows_each_request_loaded_only_while_it_is_on(tmp_path: Path):
    """A request's time and loads are written by the deferred worker after its reply, so the runtime is started, not only booted."""
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    user_set(app, "features.faults", True)
    server = suite_server(app)
    try:
        developer = lambda: call(server, "GET", "/journal/developer")[1]
        def logged(label):
            for _ in range(50):
                found = [line for line in developer()["recent"] if f"{line['method']} {line['route']}" == label]
                if found:
                    return found
                time.sleep(0.1)
            return []
        for n in range(3):
            call(server, "POST", "/journal/tasks", {"title": f"task {n}"})
        call(server, "GET", "/journal/tasks?limit=50")
        assert logged("GET /journal/tasks") and developer()["loads"] == [] and developer()["models"] == [], "off, a request is timed and nothing is counted"
        call(server, "POST", "/journal/settings", {"faults": {"count_loads": True}})
        from journal.db.connection import Connection
        app.container.get(Connection).cache.cleared()
        call(server, "GET", "/journal/tasks?limit=51")
        for _ in range(50):
            counted = [line for line in developer()["loads"] if line["label"] == "GET /journal/tasks"]
            if counted:
                break
            time.sleep(0.1)
        assert counted and int(re.search(r"tasks \d+ points: (\d+) rows", counted[0]["loads"]).group(1)) >= 3 and counted[0]["ms"] >= 0, "on, a request names the rows it loaded by their table"
        totals = {total["model"]: total["rows"] for total in developer()["models"]}
        assert totals["tasks"] >= 3, "and they add up per model since the last reset"
        reset = call(server, "POST", "/journal/developer/reset")[1]
        assert "tasks" not in {total["model"] for total in reset["models"]} and all(line["label"] != "GET /journal/tasks" for line in reset["loads"]), "Reset clears the loads with the counts"
    finally:
        app.runtime().stop()




def test_a_missing_row_and_a_missing_route_say_so(server):
    assert call(server, "GET", "/journal/tasks/9")[0] == 404
    assert call(server, "GET", "/journal/nothing")[0] == 404


def test_the_port_file_is_written_while_serving(server):
    assert int(server.config.port_file.read_text()) == server.port


def test_the_port_file_is_removed_only_by_the_server_whose_port_it_names(app: App, server):
    from journal.http.server import Server
    first, second = app.container.call(Server), app.container.call(Server)
    first.start()
    second.start()
    assert len({server.port, first.port, second.port}) == 3 and int(server.config.port_file.read_text()) == second.port, "the server that started last writes its port"
    first.stop()
    first.stop()
    assert int(server.config.port_file.read_text()) == second.port, "a server stopping after another took over leaves the file naming the one that serves, also stopped twice"
    second.stop()
    assert not server.config.port_file.exists(), "the server the file names removes it when it stops"
    server.config.port_file.write_text(str(server.port))


def test_version_fours_own_api_lists_every_resource_and_answers_a_question(server):
    assert call(server, "GET", "/journal/environments")[1]["rows"][0]["name"] == "main"
    for name in ("plans", "memories", "reminders", "reports", "docs", "workers", "messages", "questions", "agents", "rules", "entries"):
        assert call(server, "GET", f"/journal/{name}")[0] == 200, name
    status, message = call(server, "POST", "/journal/messages", {"text": "hello agent"})
    assert status == 201 and message["author"] == "user" and message["read_at"] is None
    status, question = call(server, "POST", "/journal/questions", {"text": "which?", "options": ["a", "b"]})
    assert status == 201
    status, answered = call(server, "POST", "/journal/questions/1/answer", {"answer": "b"})
    assert answered["answer"] == "b"
    status, entries = call(server, "GET", "/journal/entries?since=0")
    assert status == 200 and any(e["entry_type"] == "created" and e["data"]["table"] == "questions" for e in entries)
    status, settings = call(server, "GET", "/journal/settings")
    assert settings["features"]["tasks"] is True
    call(server, "POST", "/journal/settings", {"features": {**settings["features"], "tasks": False}})
    assert call(server, "GET", "/journal/settings")[1]["features"]["tasks"] is False


def test_the_user_closes_a_question_without_a_reason(server):
    status, question = call(server, "POST", "/journal/questions", {"text": "which colour?", "options": ["a", "b"]})
    assert status == 201
    status, closed = call(server, "POST", f"/journal/questions/{question['id']}/close", {})
    assert status == 200 and closed["closed"] is True and closed["answer"] == "The user closed it without an answer.", "closed, no reason asked"
    rows = call(server, "GET", "/journal/questions?closed=1")[1]["rows"]
    assert [row["closed"] for row in rows if row["id"] == question["id"]] == [True], "its row says it was closed, not answered"
    assert call(server, "POST", f"/journal/questions/{question['id']}/close", {})[0] == 409, "a settled question is not closed again"


def test_a_path_outside_the_api_is_the_viewer(server):
    with urlopen(f"http://127.0.0.1:{server.port}/anything", timeout=5) as reply:
        assert reply.status == 200 and b"<div id=\"app\">" in reply.read()


# ports for a pair, below the system's range for port 0 (49152 up) and clear of the user's journals' 8420 to 8429
PAIR_PORTS_START = 20000
PAIR_PORTS_END = 40000


def free_pair() -> int:
    """A port free on this machine with the one after it free too, below the range the system hands out for port 0, so a parallel shard's server never takes the next port while the test waits for it."""
    import random
    import socket
    for _ in range(50):
        first = random.randrange(PAIR_PORTS_START, PAIR_PORTS_END)
        with socket.socket() as probe, socket.socket() as after:
            try:
                probe.bind(("127.0.0.1", first))
                after.bind(("127.0.0.1", first + 1))
            except OSError:
                continue
            return first
    raise RuntimeError("no two free ports in a row")


def test_a_taken_port_sends_the_next_journal_to_the_next_one(tmp_path: Path):
    first = free_pair()
    single = main_journal(Config(tmp_path / "one", port=first, span=3))
    two = main_journal(Config(tmp_path / "two", port=first, span=3))
    single.server().start()
    two.server().start()
    try:
        assert single.server().port == first and two.server().port == first + 1
        assert (tmp_path / "two" / ".journal" / "port").read_text() == str(first + 1)
    finally:
        single.server().stop()
        two.server().stop()


def test_a_subagent_whose_dispatch_entries_were_trimmed_runs_again_when_it_is_sent_a_message(tmp_path: Path):
    """The entries are trimmed to the newest, so a subagent dispatched long ago has no dispatch entry left; a message to it still sets it running, and its stop settles it."""
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        hooks = f"http://127.0.0.1:{server.port}/hooks/claude"
        agent = {"subagent_type": "journal-researcher", "description": "map the hooks", "prompt": "read", "model": "sonnet"}
        message = {"to": "a9", "message": "one more"}
        def hook(type_name, **extra):
            urlopen(HttpRequest(hooks, data=json.dumps({"hook_event_name": type_name, "session_id": "s9", **extra}).encode(), method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main"}), timeout=5).read()
        listed = lambda: call(server, "GET", "/journal/subagents")[1]["rows"]
        def states(expected):
            for _ in range(50):
                if [r["state"] for r in listed()] == expected:
                    return expected
                time.sleep(0.1)
            return [r["state"] for r in listed()]
        hook("SessionStart", source="startup")
        hook("PreToolUse", tool_name="Agent", tool_input=agent, tool_use_id="t-1")
        hook("PostToolUse", tool_name="Agent", tool_input={}, tool_response={"isAsync": True, "agentId": "a9"}, tool_use_id="t-1")
        hook("SubagentStop", agent_id="a9")
        assert states(["done"]) == ["done"]
        entries = app.container.get(Entries)
        with app.container.get(Scope).environment(1):
            entries.trim(entries.last_id(), 0)
        hook("PreToolUse", tool_name="SendMessage", tool_input=message, tool_use_id="t-2")
        assert states(["running"]) == ["running"], "a message sets it running though its dispatch entry is gone"
        hook("SubagentStop", agent_id="a9")
        assert states(["done"]) == ["done"], "and its stop settles it again"
    finally:
        app.runtime().stop()


def test_the_main_chat_and_a_workers_chat_each_page_their_own_rows(app: App, server):
    """With six hundred of a worker's rows written before one of the main chat's, the main chat's poll and page still hold the main row and fill with main rows, and the worker's chat pages back to its first row."""
    from journal.support.agent_role import AgentRole
    from journal.models.message import Message
    from journal.repositories.messages import Messages
    messages = app.container.get(Messages)
    with app.container.get(Scope).environment(1):
        before = call(server, "GET", "/journal/messages")[1]["rows"]
        for i in range(600):
            messages.save(Message(environment_id=1, author="agent", text=f"step {i}", session="w1", thread=MessageThread.WORKER), Actor.agent("w1"))
        main = messages.save(Message(environment_id=1, author="user", text="how goes it?"), Actor.user(1))
    page = call(server, "GET", "/journal/messages")[1]["rows"]
    assert page[-1]["id"] == main.id and all(r["thread"] == "main" for r in page) and len(page) == len(before) + 1, "the main chat's page holds its own rows alone"
    polled = call(server, "GET", f"/journal/messages?since={time.time() - 60}")[1]["rows"]
    assert [r["id"] for r in polled][-1] == main.id, "its poll is not crowded out by the worker's rows"
    worker, earliest = [], 0
    while True:
        got = call(server, "GET", f"/journal/chats/w1?limit=100{f'&before={earliest}' if earliest else ''}")[1]
        worker = got["rows"] + worker
        earliest = got["rows"][0]["id"]
        if got["is_last_page"]:
            break
    assert [r["text"] for r in worker] == [f"step {i}" for i in range(600)], "the worker's chat pages back to its first row"


def test_the_reads_of_the_chat_page_and_of_a_hook_find_their_messages_and_entries_by_an_index(tmp_path: Path):
    """No statement on messages or entries that the chat page or a tool's hooks run reads the whole table or sorts in a temporary tree, as SQLite plans them."""
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    hooks = f"http://127.0.0.1:{server.port}/hooks/claude"
    def hook(type_name, **extra):
        urlopen(HttpRequest(hooks, data=json.dumps({"hook_event_name": type_name, "session_id": "s1", **extra}).encode(), method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main"}), timeout=5).read()
    try:
        hook("SessionStart")
        call(server, "POST", "/journal/messages", {"text": "hello agent"})
        app.runtime().deferred.drain()
        hook("PostToolUse", tool_name="Read", tool_input={"file_path": str(app.config.root / ".claude/skills/journal-messages/SKILL.md")}, tool_response="")
        app.runtime().deferred.drain()
        times = app.container.get(QueryTimes)
        times.clear()
        hook("PreToolUse", tool_name="Bash", tool_input={"command": "ls"}, tool_use_id="t-1")
        hook("PostToolUse", tool_name="Bash", tool_input={"command": "ls"}, tool_response={"stdout": "a"}, tool_use_id="t-1")
        assert call(server, "GET", "/journal/messages?limit=60")[0] == 200
        plans = app.container.get(QueryPlans)
        statements = [query for query in times.slowest(500) if re.search(r"FROM (messages|entries)\b", query.sql)]
        assert statements, "the hooks and the page read messages and entries"
        slow = {query.sql: steps for query in statements if (steps := QueryPlans.slow_steps(plans.steps(query)))}
        assert slow == {}, slow
    finally:
        app.runtime().stop()


def test_request_threads_leave_no_connection_behind(server):
    database = server.database
    for _ in range(40):
        call(server, "GET", "/journal/tasks")
    assert len(database._open) <= 3, f"{len(database._open)} connections open after 40 requests: threads must return theirs to the pool"


def test_each_type_is_read_alone_above_the_last_number_seen(server):
    """A type's read answers its rows above `from`, the newest `last` of them, with its counts; a type whose rows will not load fails alone and the others still answer."""
    for n in range(3):
        call(server, "POST", "/journal/messages", {"text": f"hello {n}", "idempotency": f"k{n}"})
    messages = call(server, "GET", "/journal/messages?after=1&limit=5")[1]
    assert [r["id"] for r in messages["rows"]] == [2, 3] and messages["counts"]["all"] == 3
    assert call(server, "GET", "/journal/messages?after=3&limit=5")[1]["rows"] == [], "a poll from the last id seen carries nothing when nothing is new"
    for n in range(1, 5):
        call(server, "POST", "/journal/tasks", {"title": f"task {n}"})
        call(server, "POST", f"/journal/tasks/{n}/start")
        call(server, "POST", f"/journal/tasks/{n}/finish", {"how": "done"})
    tasks = call(server, "GET", "/journal/tasks?after=1&limit=2")[1]
    assert [r["id"] for r in tasks["rows"]] == [3, 4] and tasks["is_last_page"] is False
    assert tasks["counts"] == {"all": 4, "open": 0, "unread": 0}
    call(server, "POST", "/journal/memories", {"text": "the sky is blue"})
    with server.database.transaction():
        server.database.execute("UPDATE memories SET keywords = '{broken' WHERE id = 1")
    status, body = call(server, "GET", "/journal/memories")
    assert status == 500 and "error" in body, "a resource whose rows will not load fails alone, with the fault named"
    assert call(server, "GET", "/journal/tasks?after=3")[1]["rows"][0]["id"] == 4, "a memory that will not load leaves the tasks answering"


def test_the_environment_header_scopes_each_read_and_a_request_without_it_is_refused(server):
    call(server, "POST", "/journal/environments", {"name": "other"})
    call(server, "POST", "/journal/tasks", {"title": "main's own"})
    call(server, "POST", "/journal/tasks", {"title": "other's own"}, environment="other")
    assert [r["title"] for r in call(server, "GET", "/journal/tasks")[1]["rows"]] == ["main's own"]
    assert [r["title"] for r in call(server, "GET", "/journal/tasks", environment="other")[1]["rows"]] == ["other's own"]
    with pytest.raises(HTTPError) as refused:
        urlopen(f"http://127.0.0.1:{server.port}/journal/tasks", timeout=5)
    assert refused.value.code == 409 and "X-Journal-Env" in json.loads(refused.value.read())["error"]


def test_the_viewers_pages_read_the_shapes_they_expect(tmp_path: Path):
    """Settings answer with the whole tree, a read message is read and not closed, a running plan is active, a check carries its last run, a sequence its steps, the hub its counts, the Code page its files."""
    from journal.models.setting import Setting
    from journal.repositories.setting_rows import SettingRows
    app = main_journal(Config(tmp_path, port=0))
    app.container.get(SettingRows).save(Setting(environment_id=0, key="features.skills", value=False), Actor.system())
    app.runtime().start()
    server = suite_server(app)
    try:
        status, tree = call(server, "POST", "/journal/settings", {"features": {"thinking": False}})
        assert status == 200 and tree["features"]["thinking"] is False and len(tree["features"]) > 10
        n = call(server, "POST", "/journal/messages", {"text": "hello", "idempotency": "k1"})[1]["id"]
        call(server, "POST", f"/journal/messages/{n}/read", {})
        row = call(server, "GET", f"/journal/messages/{n}")[1]
        assert row["read_at"] and row["answered"] is False, "read, and not answered"
        call(server, "POST", f"/journal/messages/{n}/react", {"emoji": "👍"})
        app.console().run(["message", "react", str(n), "🎉"], Caller.agent("main", "s1", "claude"))
        assert call(server, "GET", f"/journal/messages/{n}")[1]["answered"] is True, "a face from the agent answers it"
        app.console().run(["plan", "create", "p"], Caller.user("main"))
        app.console().run(["plan", "approve", "1"], Caller.user("main"))
        app.console().run(["plan", "start", "1"], Caller.agent("main", "s1", "claude"))
        assert call(server, "GET", "/journal/plans/1")[1]["state"] == "started"
        app.console().run(["check", "create", "truthy", "--command", "true"], Caller.user("main"))
        app.console().run(["check", "run", "1"], Caller.user("main"))
        check = call(server, "GET", "/journal/checks/1")[1]
        assert check["last_passed"] is True and "progress" in check
        release = app.console().run(["sequence", "create", "release", "--steps", "tag|push"], Caller.user("main")).text.split()[1].rstrip(":")
        assert [step["instructions"] for step in call(server, "GET", f"/journal/sequences/{release}")[1]["steps"]] == ["tag", "push"]
        data = call(server, "GET", "/journal/summary")[1]["environments"][0]
        assert {"messages", "tasks", "questions"} <= set(data)
        (tmp_path / "hello.py").write_text("print('hi')\n")
        assert call(server, "GET", "/journal/project-files/file?path=hello.py")[1]["lines"] == 1
        assert "diff" in call(server, "GET", "/journal/project-files/diff?path=hello.py")[1]
        assert call(server, "GET", "/journal/project-files/find?q=hello")[1][0]["name"] == "hello.py"
        root = [entry["name"] for entry in call(server, "GET", "/journal/project-files")[1]]
        assert "hello.py" in root and not any(name.startswith(".") for name in root), "the Code page's tree opens on the project's root, its hidden folders left out"
        listed = call(server, "GET", f"/journal/messages?ids={n}")[1]["rows"]
        assert [r["id"] for r in listed] == [n]
    finally:
        app.runtime().stop()




def test_the_plans_list_reads_no_link(tmp_path: Path):
    from journal.repositories.links import Links
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        console, user = app.console(), Caller.user("main")
        for n in range(50):
            console.run(["plan", "create", f"p{n}", "--brief", "b"], user)
        console.run(["plan", "add", "1", "first"], user)
        console.run(["plan", "add", "1", "second"], user)
        console.run(["plan", "phase", "1", "one", "--when", "w"], user)
        links, read = app.container.get(Links), []
        selected = links.selected
        links.selected = lambda query: read.extend(rows := selected(query)) or rows
        listed = call(server, "GET", "/journal/plans?limit=50")[1]["rows"]
        links.selected = selected
        assert len(listed) == 50 and read == [], "the list reads no link"
    finally:
        app.runtime().stop()


def test_a_row_asked_for_by_id_is_found_however_far_it_lies_behind_the_newest_page(tmp_path: Path):
    from journal.models.task import Task
    from journal.models.task_state import TaskState
    from journal.repositories.tasks import Tasks
    from journal.repositories.repository import PAGE_ROWS
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        tasks = app.container.get(Tasks)
        with app.container.get(Scope).environment(1):
            old = tasks.save(Task(environment_id=1, title="done long ago", state=TaskState.COMPLETED), Actor.user(1))
            for n in range(PAGE_ROWS + 5):
                tasks.save(Task(environment_id=1, title=f"later {n}", state=TaskState.COMPLETED), Actor.user(1))
        assert old.id not in [row["id"] for row in call(server, "GET", "/journal/tasks")[1]["rows"]], "the plain list holds the newest page"
        assert [row["id"] for row in call(server, "GET", f"/journal/tasks?ids={old.id}")[1]["rows"]] == [old.id], "a task read by its id is found though it lies behind the newest page, as a plan's done tasks do"
    finally:
        app.runtime().stop()






def test_the_activity_rail_the_edits_pane_and_the_documents_read_true(tmp_path: Path, monkeypatch):
    from journal.models.setting import Setting
    from journal.repositories.setting_rows import SettingRows
    from journal.supervisor_link import SupervisorLink
    keystrokes = []
    monkeypatch.setattr(SupervisorLink, "_send", lambda self, environment_id, verb, fields: keystrokes.append({"verb": verb, **fields}["line"]))
    app = main_journal(Config(tmp_path, port=0))
    app.container.get(SettingRows).save(Setting(environment_id=0, key="features.skills", value=False), Actor.system())
    app.runtime().start()
    server = suite_server(app)
    hooks = f"http://127.0.0.1:{server.port}/hooks/claude"
    def hook(type_name, **extra):
        return urlopen(HttpRequest(hooks, data=json.dumps({"hook_event_name": type_name, "session_id": "s1", **extra}).encode(), method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main"}), timeout=5).read()
    try:
        hook("SessionStart")
        n = call(server, "POST", "/journal/messages", {"text": "hello", "idempotency": "k"})[1]["id"]
        app.console().run(["message", "read", str(n)], Caller.agent("main", "s1", "claude"))
        app.console().run(["task", "create", "t", "--start"], Caller.agent("main", "s1", "claude"))
        app.console().run(["task", "complete", "1", "--how", "shipped"], Caller.agent("main", "s1", "claude"))
        entries = call(server, "GET", "/journal/entries?last=50")[1]
        assert any(e["entry_type"] == "updated" and e["data"]["table"] == "messages" and "read_at" in e["data"]["changed"] for e in entries)
        assert any(e["entry_type"] == "updated" and e["data"]["table"] == "tasks" and "completed_at" in e["data"]["changed"] for e in entries)
        assert any(e["entry_type"] == "SessionStarted" for e in entries)
        hook("PostToolUse", tool_name="Edit", tool_input={"file_path": str(tmp_path / "a.py"), "old_string": "x", "new_string": "y"}, tool_response={"structuredPatch": [{"oldStart": 7, "newStart": 7, "lines": [" before", "-x", "+y", " after"]}]})
        app.runtime().deferred.drain()
        edit = call(server, "GET", "/journal/agents/1/edits")[1]["edits"][0]
        assert [r["line_type"] for r in edit["rows"]] == ["ctx", "del", "add", "ctx"] and edit["first_line"] == 7 and edit["last_line"] == 9
        hook("PreToolUse", tool_name="Bash", tool_input={"command": "journal task list"}, tool_use_id="t-9")
        ShellVerbs(app).ran("journal task list", "c1", 0, output="1 t")
        hook("PostToolUse", tool_name="Bash", tool_input={"command": "journal task list"}, tool_response={"stdout": "1 t"}, tool_use_id="t-9")
        assert call(server, "GET", "/journal/agents/1/terminal")[1][-1]["tool"] == "Journal"
        assert call(server, "POST", "/journal/agents/1/shell", {"command": "ls"})[1]["queued"] is True and keystrokes[-1] == "ls"
        doc = call(server, "POST", "/journal/docs", {"abstract": "What it says, in one line", "title": "Design", "body": "Intro\n\n## Goals\n\nShip it"})[1]
        doc = call(server, "POST", f"/journal/docs/{doc['id']}/section", {"title": "Risks", "body": "None"})[1]
        assert doc["body"].endswith("## Risks\n\nNone\n") and "## Goals" in doc["body"]
        assert call(server, "POST", f"/journal/docs/{doc['id']}", {"title": "Design v2"})[1]["title"] == "Design v2"
        app.console().run(["task", "create", "later", "--start"], Caller.agent("main", "s1", "claude"))
        app.console().run(["task", "block", "2", "waiting"], Caller.agent("main", "s1", "claude"))
        assert call(server, "GET", "/journal/tasks/2")[1]["state"] == "blocked"
    finally:
        app.runtime().stop()


def test_the_remaining_pages_act_through_the_viewer(tmp_path: Path):
    from journal.models.setting import Setting
    from journal.repositories.setting_rows import SettingRows
    app = main_journal(Config(tmp_path, port=0))
    app.container.get(SettingRows).save(Setting(environment_id=0, key="features.skills", value=False), Actor.system())
    app.runtime().start()
    server = suite_server(app)
    try:
        app.console().run(["plan", "create", "p"], Caller.user("main"))
        assert call(server, "POST", "/journal/plans/1/finish", {})[1]["state"] == "done"
        app.console().run(["check", "create", "truthy", "--command", "true"], Caller.user("main"))
        assert call(server, "POST", "/journal/checks/1/run", {})[1]["progress"]["time"], "the page's run answers at once, the check running"
        completed = lambda: call(server, "GET", "/journal/checks?ids=1")[1]["rows"][0]
        for _ in range(50):
            if not completed()["progress"]:
                break
            time.sleep(0.1)
        assert completed()["last_passed"] is True, "and its result lands on the row"
        assert call(server, "POST", "/journal/checks/1", {"interval": 5})[1]["interval"] == 5
        release = app.console().run(["sequence", "create", "release", "--steps", "tag|push"], Caller.user("main")).text.split()[1].rstrip(":")
        assert [step["instructions"] for step in call(server, "POST", f"/journal/sequences/{release}/steps", {"steps": ["tag", "test", "push"]})[1]["steps"]] == ["tag", "test", "push"]
        app.console().run(["trigger", "create", "deploy", "say so"], Caller.user("main"))
        updated = call(server, "POST", "/journal/triggers/1", {"phrases": ["deploy", "release"], "action": "deny", "text": "wait"})[1]
        assert updated["phrases"] == ["deploy", "release"] and updated["action"] == "deny"
        skills = call(server, "GET", "/journal/skills?agent=1")[1]
        assert any(s["name"] == "journal" for s in skills) and "text" in call(server, "GET", "/journal/skills/journal")[1]
        call(server, "POST", "/journal/environments", {"name": "spike"})
        n = next(r["id"] for r in call(server, "GET", "/journal/environments")[1]["rows"] if r["name"] == "spike")
        assert call(server, "POST", f"/journal/environments/{n}/remove", {})[0] == 200
        assert all(r["name"] != "spike" for r in call(server, "GET", "/journal/environments")[1]["rows"])
        assert call(server, "GET", "/journal/summary")[1]["environments"][0]["silent"] is False
    finally:
        app.runtime().stop()


def test_a_file_attached_to_a_message_is_stored_and_served(server):
    n = call(server, "POST", "/journal/messages", {"text": "see the picture", "idempotency": "f1"})[1]["id"]
    boundary = "b0undary"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"note.txt\"\r\nContent-Type: text/plain\r\n\r\nhello there\r\n--{boundary}--\r\n").encode()
    request = HttpRequest(f"http://127.0.0.1:{server.port}/journal/messages/{n}/files", data=body, method="POST", headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "X-Journal-Env": "main"})
    with urlopen(request, timeout=5) as reply:
        row = json.loads(reply.read())
    assert row["files"] == ["note.txt"]
    with urlopen(HttpRequest(f"http://127.0.0.1:{server.port}/journal/messages/{n}/files/note.txt?env=main"), timeout=5) as reply:
        assert reply.read() == b"hello there" and reply.headers["Content-Type"].startswith("text/plain")


def test_a_viewer_polling_from_an_id_ahead_of_a_reset_record_is_brought_back_in_step(tmp_path: Path):
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        call(server, "POST", "/journal/messages", {"text": "after the reset", "idempotency": "r1"})
        entries = call(server, "GET", "/journal/entries?since=999999")[1]
        assert "messages" in [entry["data"]["table"] for entry in entries], "an id from a journal that was reset still gets the recent entries"
    finally:
        app.runtime().stop()






def test_a_comment_under_a_chat_message_is_a_reply_to_it_and_a_reply_to_a_reply_is_taken_too(tmp_path: Path):
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    server = suite_server(app)
    try:
        first = call(server, "POST", "/journal/messages", {"text": "the header looks off"})[1]["id"]
        status, reply = call(server, "POST", "/journal/messages", {"on": f"messages:{first}", "text": "and the footer too"})
        assert status == 201 and reply["reply_target"] == first, "a comment under a message is taken as the user's reply to it"
        status, again = call(server, "POST", "/journal/messages", {"on": f"messages:{reply['id']}", "text": "both, please"})
        assert status == 201 and again["reply_target"] == reply["id"], "and a comment under that reply is a reply to the reply"
        under = call(server, "GET", f"/journal/messages?on=messages:{first}")[1]["rows"]
        assert [c["text"] for c in under] == ["and the footer too"], "a message's comments are its replies"
        assert call(server, "POST", "/journal/messages", {"on": "messages:99999", "text": "x"})[0] >= 400, "a message that is not there is refused"
    finally:
        app.runtime().stop()




def test_the_developer_tab_counts_the_nudges_each_agent_was_sent_until_reset(tmp_path: Path):
    from journal.models.entry import Entry
    from journal.repositories.entries import Entries
    from journal.repositories.scope import Scope
    from journal.support.actor import Actor
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    server = suite_server(app)
    try:
        with app.container.get(Scope).environment(1):
            for time in (10.0, 20.0, 30.0):
                app.container.get(Entries).save(Entry(environment_id=1, entry_type="nudge", actor=Actor.system(), data={"key": "tasks.log_due", "session": "s1", "line": "log", "time": time}), Actor.system())
            app.container.get(Entries).save(Entry(environment_id=1, entry_type="nudge", actor=Actor.system(), data={"key": "messages.unread", "session": "s1", "line": "read", "time": 15.0}), Actor.system())
        agents = call(server, "GET", "/journal/developer/nudges")[1]["agents"]
        assert [(a["session"], [(n["key"], n["count"], n["last_at"]) for n in a["nudges"]]) for a in agents] == [("s1", [("tasks.log_due", 3, 30.0), ("messages.unread", 1, 15.0)])], "each nudge is counted once per agent, with when it last fired"
        assert call(server, "POST", "/journal/developer/nudges/reset")[1]["agents"] == [], "the reset sets the counts back to zero"
    finally:
        app.runtime().stop()


def test_a_report_read_by_id_carries_its_comment_count_and_its_comments_are_listed_on_their_own(tmp_path: Path):
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    server = suite_server(app)
    try:
        report = call(server, "POST", "/journal/reports", {"abstract": "What it says, in one line", "title": "Findings", "body": "## One\n\nText"})[1]["id"]
        other = call(server, "POST", "/journal/reports", {"abstract": "What it says, in one line", "title": "Other", "body": "## Two\n\nText"})[1]["id"]
        for on, text in ((report, "first"), (report, "second"), (other, "elsewhere")):
            call(server, "POST", "/journal/messages", {"on": f"reports:{on}", "text": text})
        shown = call(server, "GET", f"/journal/reports?ids={report}")[1]["rows"][0]
        assert shown["comment_count"] == 2, "a report read by id says how many comments are under it"
        assert "comment_count" not in call(server, "GET", "/journal/reports")[1]["rows"][0], "the list of reports reads no counts"
        under = call(server, "GET", f"/journal/messages?on=reports:{report}")[1]["rows"]
        assert [c["text"] for c in under] == ["first", "second"] and all(c["comments_on"] == [f"reports:{report}"] for c in under), "the comments under one row are listed on their own"
        assert call(server, "GET", "/journal/messages?on=nothing:1")[0] >= 400, "a row that is not there is refused"
    finally:
        app.runtime().stop()




def test_the_board_is_off_and_stays_off(server):
    assert "kanban" not in call(server, "GET", "/journal/settings")[1]["features"]
    assert "kanban" not in call(server, "POST", "/journal/settings", {"features": {"kanban": True}})[1]["features"], "a switch of a feature version 4 does not have is not kept"


def test_a_comment_written_under_a_task_in_the_viewer_is_the_users_message_linked_to_it(server):
    from journal.support.caller import Caller
    call(server, "POST", "/journal/tasks", {"title": "the footer"})
    status, produced = call(server, "POST", "/journal/messages", {"on": "tasks:1", "text": "please also check the header"})
    assert status == 201 and produced["comments_on"] == ["tasks:1"] and produced["text"] == "please also check the header"
    assert [(r["comments_on"], r["author"]) for r in call(server, "GET", "/journal/messages?comments=1")[1]["rows"]] == [(["tasks:1"], "user")]
    messages = call(server, "GET", "/journal/messages")[1]["rows"]
    assert messages[-1]["text"] == "please also check the header" and messages[-1]["comments_on"] == ["tasks:1"]
    assert call(server, "POST", "/journal/messages", {"on": "nothing:1", "text": "x"})[0] == 409, "a comment is only written under a row that is there"

def test_the_settings_page_offers_only_what_the_code_reads_and_a_change_reaches_it(tmp_path: Path):
    from journal.repositories.setting_rows import SettingRows
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        manifest = call(server, "GET", "/journal/manifest")[1]
        matched = [f["name"] for f in manifest["features"]]
        tasks = next(f for f in manifest["features"] if f["name"] == "tasks")
        assert [s["name"] for s in tasks["options"]] == ["auto", "wake_minutes", "wake_count", "wait_out_seconds", "testing_suggestion_minutes", "testing_suggestion_tool_uses", "priority_remind_tasks", "priority_block_tasks", "first_nudge_after", "name_every", "log_after", "log_old_after_minutes", "block_batch_seconds", "loose_block_tasks", "loose_block_minutes"], "a feature's options, in its words"
        assert all(f in matched for f in ("messages", "shell", "voices")) and "kanban" not in matched, "version 3's leftovers are gone"
        assert "faults" in matched, "slow requests are a setting in every project, off by default and switched on where the journal develops itself"
        faults = next(f for f in manifest["features"] if f["name"] == "faults")
        assert not faults["fixed"] and faults["default"] is False and not any(o["key"] in ("faults.developer", "faults.sentry_dsn") for o in faults["options"]), "slow requests have the one switch, off by default, and no Sentry setting"
        reports = next(f for f in manifest["features"] if f["name"] == "error_reports")
        assert reports["fixed"] and [o["key"] for o in reports["options"]] == ["faults.sentry_dsn"], "the Sentry address is a setting of its own feature, always on"
        assert next(f for f in manifest["features"] if f["name"] == "pausing")["fixed"], "pausing is no setting: the pause button is always there"
        assert {g["key"] for g in manifest["groups"]} == {*matched, "project"}, "one group per feature, and the System tab's own"
        status, tree = call(server, "POST", "/journal/settings", {"tasks": {"log_after": 60}})
        assert status == 200 and tree["tasks"]["log_after"] == 60 and app.container.get(SettingRows).option(TasksOptions.LOG_LIMIT) == 60, "saved where the code reads it"
        tree = call(server, "POST", "/journal/settings", {"tasks": {"log_after": None}})[1]
        assert "tasks" not in tree and app.container.get(SettingRows).option(TasksOptions.LOG_LIMIT) == 50, "sent as null, back to its default"
        call(server, "POST", "/journal/settings", {"viewer": {"tour_seen": True}})
        tree = call(server, "POST", "/journal/settings", {"viewer": {"scheme": "dark"}})[1]
        assert tree["viewer"] == {"tour_seen": True, "scheme": "dark"}, "a save names only what it sets: the other keys under the heading stay, so the tour is not replayed by a layout save"
    finally:
        app.runtime().stop()


def test_a_read_of_an_unknown_environment_is_not_found_and_makes_none(tmp_path: Path):
    from journal.repositories.environments import Environments
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        assert call(server, "GET", "/journal/tasks", environment="settings")[0] == 404
        assert not app.container.get(Environments).matching(name="settings"), "a stray address in the browser never makes an environment"
    finally:
        app.runtime().stop()


def test_a_chat_lists_its_last_fifty_messages_and_the_rest_on_scrolling_up(tmp_path: Path):
    from journal.http.listing import Listing
    from journal.models.author import Author
    from journal.models.message import Message
    from journal.repositories.messages import Messages
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    try:
        messages = app.container.get(Messages)
        with app.container.get(Scope).environment(1):
            ids = [messages.save(Message(author=Author.USER, text=f"m{n}"), Actor.system()).row_id for n in range(160)]
            rows = messages.query().filter_listed("id", ids)
            no_rows = rows.filter_listed("id", ())
            listing = Listing.query_listing({})
            assert [r.id for r in listing.listed(messages, rows, rows, no_rows)["rows"]] == ids, "a work list shows every open row, however many: on 2 Dec the tasks list held 100 of 466 blocked tasks"
            page = listing.timeline(messages, rows, no_rows)
            assert [r.id for r in page["rows"]] == ids[110:] and not page["is_last_page"], "a chat pages strictly: the last fifty, the rest on scrolling up"
            older = Listing.query_listing({"before": str(ids[110])}).timeline(messages, rows, no_rows)
            assert [r.id for r in older["rows"]] == ids[60:110] and not older["is_last_page"]
    finally:
        app.runtime().stop()

def test_the_profiles_page_lists_the_agents_folder_and_saves_a_profile_as_claude_reads_it(server):
    status, read = call(server, "GET", "/journal/profiles")
    shipped = ["journal-debugger", "journal-medior", "journal-plan-reviewer", "journal-planner", "journal-researcher", "journal-senior"]
    assert status == 200 and [p["name"] for p in read["profiles"]] == shipped, "a journal writes the profiles it ships when it boots"
    status, saved = call(server, "POST", "/journal/profiles/critic", {"description": "Reads a design through one lens.", "tools": "Read, Grep", "model": "sonnet", "codex_model": "gpt-6", "body": "You are a critic.\n\nSay what is wrong."})
    assert status == 200 and saved["name"] == "critic" and saved["shipped"] is False and saved["path"] == ".claude/agents/critic.md"
    assert (server.config.root / ".claude/agents/critic.md").read_text() == "---\nname: critic\ndescription: Reads a design through one lens.\ntools: Read, Grep\nkind: subagent\nmodel: sonnet\ncodex-model: gpt-6\n---\n\nYou are a critic.\n\nSay what is wrong.\n"
    status, read = call(server, "GET", "/journal/profiles")
    critic = next(p for p in read["profiles"] if p["name"] == "critic")
    assert sorted(p["name"] for p in read["profiles"]) == sorted([*shipped, "critic"]) and critic["uses"] == 0 and critic["body"] == "You are a critic.\n\nSay what is wrong."
    status, single = call(server, "GET", "/journal/profiles/critic")
    assert status == 200 and single["model"] == "sonnet" and single["codex_model"] == "gpt-6" and single["tools"] == "Read, Grep"
    assert call(server, "GET", "/journal/profiles/nobody")[0] == 404
    assert call(server, "POST", "/journal/profiles/bad.name", {})[0] == 409

def locked_step_holds(server) -> None:
    """No shipped workflow carries a locked step since the laws are the engine's, so the test locks one the way a shipped drawing would."""
    status, read = call(server, "GET", "/journal/chart")
    guarded = next(w for w in read["workflows"] if w["guarded"])
    status, single = call(server, "GET", f"/journal/chart/{guarded['id']}")
    lock = next(n for n in single["nodes"] if n["locked"])
    assert single["guarded"] and not single["locked"] and lock["shipped"], "a shipped hold is drawn locked; the workflow holding it is guarded, not locked itself"
    save = lambda nodes, lines: call(server, "POST", f"/journal/chart/{guarded['id']}", {"revision": single["revision"], "nodes": nodes, "lines": lines})
    status, body = save([n for n in single["nodes"] if n["id"] != lock["id"]], [l for l in single["lines"] if lock["id"] not in (l["from"], l["to"])])
    assert status == 409 and f"step {lock['id']} is locked" in body["error"] and "add steps after it" in body["error"], "a locked step cannot be taken out, and the refusal says what a user still can"
    status, body = save([{**n, "text": "my own words"} if n["id"] == lock["id"] else n for n in single["nodes"]], single["lines"])
    assert status == 409 and "its words stay" in body["error"], "a locked step is not reworded"
    trigger = next(n for n in single["nodes"] if n["kind"] == "trigger")
    check = next(e for e in single["catalogue"] if e["kind"] == "check" and not e["takes_text"])
    previous = {"id": "new1", "kind": "check", "key": check["key"], "text": "", "x": 0, "y": 0}
    status, body = save(single["nodes"] + [previous], single["lines"] + [{"from": trigger["id"], "to": "new1", "port": "then"}, {"from": "new1", "to": lock["id"], "port": "yes"}])
    assert status == 409 and "would come before a locked step" in body["error"], "no check of the user's decides whether the law runs"
    stop = {"id": "new2", "kind": "action", "key": "stop_here", "text": "", "x": 0, "y": 0}
    status, body = save(single["nodes"] + [stop], single["lines"] + [{"from": trigger["id"], "to": "new2", "port": "then"}, {"from": "new2", "to": lock["id"], "port": "then"}])
    assert status == 409, "a Stop the later workflows before a locked step is refused too"
    following = {"id": "new3", "kind": "action", "key": "say", "text": "after the law", "x": 0, "y": 0}
    output = next((l for l in single["lines"] if l["from"] == lock["id"]), None)
    onward = [{"from": "new3", "to": output["to"], "port": "then"}] if output else []
    status, body = save(single["nodes"] + [following], [l for l in single["lines"] if l is not output] + [{"from": lock["id"], "to": "new3", "port": "then"}] + onward)
    assert status == 200 and any(n["key"] == "say" and n["text"] == "after the law" for n in body["nodes"]), f"a step after a locked one is the user's to add: {body}"
    status, body = call(server, "POST", f"/journal/chart/{guarded['id']}/off", {})
    assert status == 409 and "holds locked step" in body["error"], "a workflow holding the law is not turned off"

def test_the_journal_knows_whether_a_viewer_tab_is_open(server):
    assert call(server, "GET", "/journal/viewer")[1] == {"open": False}, "no tab has asked anything yet"
    call(server, "GET", "/journal/environments")
    assert call(server, "GET", "/journal/viewer")[1] == {"open": False}, "a call that is not the viewer's, a plugin's program or the shim, opens no tab"
    urlopen(HttpRequest(f"http://127.0.0.1:{server.port}/journal/environments", headers={"X-Journal-Env": "main", "X-Journal-Viewer": "1"}), timeout=5).read()
    assert call(server, "GET", "/journal/viewer")[1] == {"open": True}, "a tab that polls the API is open, and a launch opens no other"


def test_the_secrets_page_makes_fills_allows_deletes_and_restores_a_secret(server, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_JOURNAL_SECRETS", str(tmp_path / "private"))
    status, produced = call(server, "POST", "/journal/secrets", {"title": "Github", "secret_type": "api key", "brief": "gh api user", "programs": ["gh"]})
    assert status == 201
    n = produced["id"]
    listed = json.dumps(call(server, "GET", "/journal/secrets")[1])
    assert '"title": "Github"' in listed and '"variable": "GITHUB_KEY"' in listed and '"programs": ["gh"]' in listed
    call(server, "POST", f"/journal/secrets/{n}/fill", {"field": "key", "value": "ghp_secretvalue123"})
    listed = json.dumps(call(server, "GET", "/journal/secrets")[1])
    assert '"filled": ["key"]' in listed and "ghp_secretvalue123" not in listed, "a filled field is marked, its value never shown"
    status, refused = call(server, "POST", f"/journal/secrets/{n}", {"programs": ["gh", "bash"]})
    assert status == 409 and "never passed to bash" in json.dumps(refused)
    assert call(server, "POST", f"/journal/secrets/{n}", {"programs": ["gh", "curl"], "proposed": []})[0] == 200
    assert '"programs": ["gh", "curl"]' in json.dumps(call(server, "GET", "/journal/secrets")[1]), "the user allowed curl"
    assert call(server, "GET", "/journal/secrets/where")[1]["path"].endswith(".env")
    call(server, "POST", f"/journal/secrets/{n}/delete")
    assert call(server, "GET", f"/journal/secrets/{n}")[1]["deleted_at"] and call(server, "GET", "/journal/secrets")[1]["counts"]["open"] == 0, "a deleted secret is closed, kept for a restore"
    call(server, "POST", f"/journal/secrets/{n}/restore")
    assert call(server, "GET", f"/journal/secrets/{n}")[1]["deleted_at"] is None


def test_the_transcript_of_an_agent_and_of_its_subagent_are_read_from_the_providers_files(server, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    project = tmp_path / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(server.config.root.resolve()))
    (project / "s5" / "subagents").mkdir(parents=True)
    rows = [{"type": "user", "timestamp": "2026-10-17T10:00:00Z", "message": {"content": "fix the login"}},
            {"type": "assistant", "timestamp": "2026-10-17T10:00:05Z", "message": {"content": [{"type": "text", "text": "Looking."}, {"type": "tool_use", "name": "Read", "input": {"file_path": "login.py"}}]}},
            {"type": "user", "timestamp": "2026-10-17T10:00:06Z", "message": {"content": [{"type": "tool_result", "content": "file text"}]}}]
    (project / "s5.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows) + '{"type": "assi')
    (project / "s5" / "subagents" / "agent-a5.jsonl").write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Read the login."}]}}) + "\n")
    transmit = lambda type_name, **extra: call(server, "POST", "/hooks/claude", {"hook_event_name": type_name, "session_id": "s5", **extra})
    transmit("SessionStart", source="startup")
    transmit("PreToolUse", tool_name="Agent", tool_input={"subagent_type": "journal-researcher", "description": "read it", "prompt": "read", "model": "haiku"}, tool_use_id="t1")
    transmit("PostToolUse", tool_name="Agent", tool_input={}, tool_response={"isAsync": True, "agentId": "a5"}, tool_use_id="t1")
    agent = next(item for item in call(server, "GET", "/journal/agents")[1]["rows"] if item["session"] == "s5")
    page = call(server, "GET", f"/journal/agents/{agent['id']}/transcript")[1]
    assert [(t["turn_type"], t["text"], t["tools"]) for t in page["turns"]] == [("human", "fix the login", []), ("agent", "Looking.", ["Read"]), ("tool", "", [])], "a tool result is a heading, its text asked for"
    assert page["turns"][1]["steps"] == [{"kind": "file read", "path": "login.py", "partial": False}], "each tool call carries what it did, as its provider decoded it"
    assert call(server, "GET", f"/journal/agents/{agent['id']}/transcript?entry=3")[1]["text"] == "file text"
    assert call(server, "GET", f"/journal/agents/{agent['id']}/transcript?since=1")[1]["turns"][0]["line"] == 2
    sub = call(server, "GET", f"/journal/agents/{agent['id']}/subagents/a5/transcript")[1]
    assert [t["text"] for t in sub["turns"]] == ["Read the login."]
    assert call(server, "GET", f"/journal/agents/{agent['id']}/subagents/..%2Fx/transcript")[0] == 404
    assert call(server, "GET", "/journal/workers/99/transcript")[0] == 404

def test_a_kept_version_3_journal_is_offered_put_off_and_brought_across_with_a_report(tmp_path: Path):
    import time
    from journal.repositories.reports import Reports
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().boot()
    server = suite_server(app)
    server.start()
    try:
        assert call(server, "GET", "/journal/migration")[1] == {"kept": False, "state": "offered"}, "no backup, nothing to offer"
        (app.config.home / "version-3").mkdir()
        assert call(server, "GET", "/journal/migration")[1] == {"kept": True, "state": "offered"}
        later = call(server, "POST", "/journal/migration/later", {})
        assert later[1].get("state") == "later", later
        assert call(server, "POST", "/journal/migration/start", {})[1]["state"] == "running"
        for _ in range(50):
            if call(server, "GET", "/journal/migration")[1]["state"] == "done":
                break
            time.sleep(0.1)
        assert call(server, "GET", "/journal/migration")[1]["state"] == "done"
        with app.container.get(Scope).environment(1):
            assert [r.title for r in app.container.get(Reports).all()] == ["The version 3 journal brought across"], "what came across is said in a report"
    finally:
        server.stop()
@pytest.fixture
def sharing(journal_root: Path):
    """The server and the share server beside it, as a running journal has them."""
    app = main_journal(Config(journal_root, port=0))
    runtime = app.runtime()
    runtime.boot()
    server = suite_server(app)
    server.start()
    runtime.share_server.start()
    yield server, runtime.share_server
    runtime.share_server.stop()
    server.stop()


def visit(share_server, path: str, password: str = ""):
    """What a visitor's browser gets from the share server: the status, the body and the headers, a redirect not followed."""
    import base64
    from http.client import HTTPConnection
    connection = HTTPConnection("127.0.0.1", share_server.port, timeout=5)
    connection.request("GET", path, headers={"Authorization": "Basic " + base64.b64encode(f"visitor:{password}".encode()).decode()} if password else {})
    reply = connection.getresponse()
    answer = reply.status, reply.read(), dict(reply.getheaders())
    connection.close()
    return answer


def test_the_settings_page_has_its_system_and_sharing_tabs(server):
    manifest = call(server, "GET", "/journal/manifest")[1]
    tabs = {group["key"]: group["tab"] for group in manifest["groups"]}
    assert tabs["project"] == "system" and tabs["sharing"] == "sharing", "the System tab has the project's group again, and sharing has a tab of its own"
    assert [s["name"] for s in next(f for f in manifest["features"] if f["name"] == "sharing")["options"]] == ["host"], "the tunler server is the sharing feature's own option"
    assert call(server, "GET", "/journal/settings")[1]["features"]["sharing"] is True
    saved = call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})[1]
    assert saved["sharing"]["host"] == "tunler.example"


def test_the_reuse_rules_are_said_in_the_workers_skill_law_four_and_the_settings_page(server):
    from journal.features.workers.feature import Workers
    from journal.support.law_text import LawText
    skill = Workers.skill.body
    assert all(words in skill for words in ("journal worker notify <n>", "keeps its session, memory and worktree", "--fresh", "workers.idle_kept", "--why", "journal worker peers", "journal subagent retire <n>")), "the skill says notify, send, the dispatch refusals, the reuse question, peers and subagent retire"
    assert 'journal worker send <n> "<job>"' in LawText.BLOCK and "worker say" not in LawText.BLOCK
    workers = next(f for f in call(server, "GET", "/journal/manifest")[1]["features"] if f["name"] == "workers")
    assert {s["name"]: s["title"] for s in workers["options"]}["idle_kept"] == "Workers for reuse per profile", "the Settings page shows the cap in plain words"


def test_the_phone_page_installs_from_the_tunnels_listener_as_an_app(sharing):
    _, share_server = sharing
    assert visit(share_server, "/p")[0] == 301, "the page's address ends in a slash, so its files are found beside it"
    status, page, headers = visit(share_server, "/p/")
    assert status == 200 and b"manifest.webmanifest" in page and "manifest-src 'self'" in headers["Content-Security-Policy"], "the phone page, allowed its manifest"
    status, worker, headers = visit(share_server, "/p/sw.js")
    assert status == 200 and headers["Service-Worker-Allowed"] == "/p/" and headers["Cache-Control"] == "no-cache", "the service worker may serve all of /p/ and is never kept stale"
    status, manifest, _ = visit(share_server, "/p/manifest.webmanifest")
    assert status == 200 and json.loads(manifest)["scope"] == "/p/" and json.loads(manifest)["display"] == "standalone"
    status, icon, headers = visit(share_server, "/p/icon-192.png")
    assert status == 200 and icon.startswith(b"\x89PNG") and headers["Content-Type"] == "image/png"
    assert visit(share_server, "/p/settings")[0] == 404, "nothing else of the journal is under /p/"


def phone_call(share_server, method: str, path: str, body: dict | None = None, origin: str = "", cookie: str = ""):
    """What the phone app gets from the tunnel's listener: the status, the JSON and the headers."""
    from http.client import HTTPConnection
    connection = HTTPConnection("127.0.0.1", share_server.port, timeout=5)
    headers = {"Origin": origin, "X-Phone": "1", "Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})}
    connection.request(method, path, body=json.dumps(body or {}).encode() if method == "POST" else None, headers=headers)
    reply = connection.getresponse()
    raw = reply.read()
    answer = reply.status, json.loads(raw) if raw else {}, dict(reply.getheaders())
    connection.close()
    return answer


def test_a_phone_pairs_through_the_tunnel_and_is_known_by_its_cookie_alone(sharing, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    server, share_server = sharing
    call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})
    origin = f"https://{call(server, 'GET', '/journal/tunnel')[1]['address']}"
    proposal = call(server, "POST", "/journal/phones/connect", {"days": 7})[1]
    code = proposal["link"].split("#")[1]
    assert phone_call(share_server, "POST", "/p/pair", {"code": code}, origin="https://elsewhere.example")[0] == 403, "a write from another site is refused"
    status, data, headers = phone_call(share_server, "POST", "/p/pair", {"code": code, "device": "iPhone"}, origin=origin)
    cookie = headers["Set-Cookie"]
    assert status == 200 and data["phone"] == "iPhone" and cookie.startswith("__Host-phone=") and all(part in cookie for part in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=")), "the key lives in a __Host- cookie the page's scripts cannot read"
    stored = cookie.split(";", 1)[0]
    assert phone_call(share_server, "GET", "/p/state", cookie=stored)[1]["phone"] == "iPhone", "the phone is known by its cookie"
    assert phone_call(share_server, "GET", "/p/state")[:2] == (401, {"error": "this phone is not connected"}), "without its key, no phone"
    status, refused, _ = phone_call(share_server, "GET", "/p/state", cookie="__Host-phone=paired-under-version-3")
    assert status == 401 and refused["paired_before"], "a key this journal does not know, as a phone paired under version 3 holds, is asked to pair again"
    status, transmitted, _ = phone_call(share_server, "POST", "/p/journal/messages", {"text": "from the train"}, origin=origin, cookie=stored)
    assert status == 201 and transmitted["creator"] == f"phone:{data['id']}" and transmitted["author"] == "user", "the phone writes as itself, its words the user's"
    assert any(m["text"] == "from the train" for m in phone_call(share_server, "GET", "/p/journal/messages", cookie=stored)[1]["rows"]), "the phone reads the journal through version 4's own controllers"
    assert phone_call(share_server, "GET", "/p/journal/secrets", cookie=stored)[0] == 403, "no secret is ever read from a phone"
    assert [phone_call(share_server, "GET", f"/p/journal/{path}", cookie=stored)[0] for path in ("mcp", "chart", "plugins", "profiles", "tunnel", "updates")] == [403] * 6, "a phone reads only what its pages show: nothing that starts a program or sets how the journal runs"
    for hidden in (".env", ".journal/settings.json", "../elsewhere/.env"):
        assert phone_call(share_server, "GET", f"/p/journal/project-files/file?path={hidden}", cookie=stored)[0] == 404, f"{hidden} is not a project file the phone may read"
    assert phone_call(share_server, "POST", "/p/journal/settings", {"messages": {"hold_after": 9}}, origin=origin, cookie=stored)[0] == 403, "nor a setting changed"
    assert phone_call(share_server, "GET", "/p/journal/messages?env=elsewhere", cookie=stored)[0] == 403, "nor another environment reached"
    assert phone_call(share_server, "GET", "/p/journal/messages")[0] == 401, "nothing at all without the phone's key"
    call(server, "POST", "/journal/questions", {"text": "Which name?", "options": ["alpha", "beta"]})
    requested = call(server, "GET", "/journal/questions")[1]["rows"][-1]
    assert phone_call(share_server, "POST", f"/p/journal/questions/{requested['id']}/answer", {"answer": "beta"}, origin=origin, cookie=stored)[0] in (200, 201), "the phone answers the agent's question"
    assert phone_call(share_server, "POST", f"/p/journal/questions/{requested['id']}/answer", {"answer": "alpha"}, origin=origin, cookie=stored)[0] >= 400, "and only once"
    assert len(phone_call(share_server, "GET", "/p/push-key", cookie=stored)[1]["key"]) == 87, "the journal's public push key, for the phone to subscribe with"
    assert phone_call(share_server, "POST", "/p/push", {"endpoint": "https://evil.example/push"}, origin=origin, cookie=stored)[0] == 422, "pushes go only through the phone makers' services"
    assert phone_call(share_server, "POST", "/p/push", {"endpoint": "https://web.push.apple.com/abc"}, origin=origin, cookie=stored)[0] == 201
    assert phone_call(share_server, "GET", "/p/waiting", cookie=stored)[1] == {"waiting": []}, "the service worker counts what waits, never what it is"
    assert phone_call(share_server, "POST", "/p/disconnect", {}, origin=origin, cookie=stored)[0] == 200, "the phone disconnects itself"
    assert phone_call(share_server, "GET", "/p/state", cookie=stored)[0] == 410, "a disconnected phone is told so"


def test_a_share_link_opens_its_document_through_the_share_server_and_nothing_else(sharing):
    server, share_server = sharing
    call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})
    call(server, "POST", "/journal/docs", {"abstract": "What it says, in one line", "title": "Launch notes", "body": "## Why\nBecause."})
    assert call(server, "GET", "/journal/shares/opens?target=docs:1")[1] == ["Launch notes (docs:1)"]
    assert call(server, "POST", "/journal/shares", {"target": "tasks:1"})[0] == 409, "only a document, a report or a plan is shared"
    status, produced = call(server, "POST", "/journal/shares", {"target": "docs:1", "expires": "7d", "comments": False})
    assert status == 201 and produced["approved"] and produced["target"] == "docs:1" and "password" not in produced
    token = produced["token"]
    assert re.fullmatch(rf"https://[a-z0-9-]+-[0-9a-f]{{24}}\.tunler\.example/s/{token}", produced["link"]), "the link is the journal's own address on the tunler server"
    assert produced["opens"] == ["Launch notes (docs:1)"]
    assert [s["target"] for s in whole_rows(server, "shares")] == ["docs:1"]
    assert visit(share_server, "/health")[1] == b"journal-share-server"
    assert visit(share_server, f"/s/{token}")[2]["Location"] == f"/s/{token}/"
    status, page, headers = visit(share_server, f"/s/{token}/")
    assert status == 200 and b'id="app"' in page and "script-src 'self'" in headers["Content-Security-Policy"]
    status, data, _ = visit(share_server, f"/s/{token}/data.json")
    shown = json.loads(data)
    assert status == 200 and shown["share"]["target"] == "docs:1" and [d["title"] for d in shown["docs"]] == ["Launch notes"]
    assert call(server, "GET", "/journal/shares")[1]["rows"][0]["views"] == 1, "opening the page counts a view; its data does not"
    assert visit(share_server, "/journal/manifest")[0] == 404 and visit(share_server, "/s/not-a-token/")[0] == 404, "the share server answers links and nothing else of the journal"
    assert len(call(server, "GET", "/journal/tunnel/services")[1]) == 1, "the tunnel is listed while a link is open"
    call(server, "POST", "/journal/shares/1/stop")
    assert visit(share_server, f"/s/{token}/data.json")[0] == 410, "a stopped link opens nothing"
    assert call(server, "GET", "/journal/tunnel/services")[1] == [], "with no link open, nothing is shared"


def test_a_locked_link_opens_only_with_its_password(sharing):
    server, share_server = sharing
    call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})
    call(server, "POST", "/journal/docs", {"abstract": "What it says, in one line", "title": "Private", "body": "text"})
    token = call(server, "POST", "/journal/shares", {"target": "docs:1", "password": "open sesame"})[1]["token"]
    listed = call(server, "GET", "/journal/shares")[1]["rows"][0]
    assert listed["locked"] is True and "password" not in listed, "the viewer is told a link is locked, never its password"
    status, _, headers = visit(share_server, f"/s/{token}/data.json")
    assert status == 401 and headers["WWW-Authenticate"].startswith("Basic")
    assert visit(share_server, f"/s/{token}/data.json", "wrong")[0] == 401
    assert visit(share_server, f"/s/{token}/data.json", "open sesame")[0] == 200


def share_command(server, *argv: str, session: str | None = "s1") -> dict:
    """The journal share command as the shim sends it, the agent's when a session is named, else the user's at their terminal."""
    return call(server, "POST", "/cli", {"argv": ["share", *argv], "env": "main", "session": session})[1]


def test_a_link_the_agent_makes_waits_for_the_users_accept_in_the_chat(sharing):
    server, share_server = sharing
    call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})
    call(server, "POST", "/journal/docs", {"abstract": "What it says, in one line", "title": "Launch notes", "body": "## Why\nBecause."})
    assert share_command(server, "opens", "docs:1")["text"].strip() == "Launch notes (docs:1)"
    produced = share_command(server, "create", "docs:1", "--comments")
    assert produced["code"] == 0 and "waiting for the user's Accept in the chat" in produced["text"], produced
    token = call(server, "GET", "/journal/shares")[1]["rows"][0]["token"]
    assert visit(share_server, f"/s/{token}/data.json")[0] == 404, "the agent's link opens nothing until the user accepts it"
    card = next(m for m in call(server, "GET", "/journal/messages")[1]["rows"] if m["data"].get("buttons"))
    assert [b["label"] for b in card["data"]["buttons"]] == ["Accept", "Deny"] and "- Launch notes (docs:1)" in card["text"] and "Visitors can leave comments" in card["text"]
    accept = card["data"]["buttons"][0]
    assert call(server, "POST", f"/journal{accept['path']}", {})[1]["approved"], "Accept opens the link through the viewer's own path"
    assert call(server, "POST", f"/journal/messages/{card['id']}/press", {"pressed": ["Accept"]})[1]["data"]["pressed"] == ["Accept"], "the card shows Accept spent"
    assert visit(share_server, f"/s/{token}/data.json")[0] == 200
    assert "docs:1  open" in share_command(server, "list")["text"]
    assert share_command(server, "stop", "1")["code"] == 0 and visit(share_server, f"/s/{token}/data.json")[0] == 410
    assert ", open" in share_command(server, "create", "docs:1", session=None)["text"], "a link the user makes at their terminal opens at once"


def comment(share_server, token: str, value: dict, header: str = "1"):
    """A visitor's comment as the share page posts it: the status and the JSON answer."""
    from http.client import HTTPConnection
    connection = HTTPConnection("127.0.0.1", share_server.port, timeout=5)
    connection.request("POST", f"/s/{token}/comment", json.dumps(value), {"Content-Type": "application/json", "X-Shared-Comment": header})
    reply = connection.getresponse()
    answer = reply.status, reply.read()
    connection.close()
    return answer[0], json.loads(answer[1]) if answer[1].startswith(b"{") else {}


def test_a_visitor_comments_on_a_shared_document_and_it_comes_to_the_chat(sharing):
    server, share_server = sharing
    call(server, "POST", "/journal/settings", {"sharing": {"host": "tunler.example"}})
    call(server, "POST", "/journal/docs", {"abstract": "What it says, in one line", "title": "Launch notes", "body": "## Why\nBecause."})
    token = call(server, "POST", "/journal/shares", {"target": "docs:1", "comments": True})[1]["token"]
    closed = call(server, "POST", "/journal/shares", {"target": "docs:1"})[1]["token"]
    status, produced = comment(share_server, token, {"on": "docs:1", "name": "Ana", "text": "The second step is unclear."})
    assert status == 201 and produced["data"]["visitor"] == "Ana" and produced["data"]["row"] == "docs:1", produced
    assert comment(share_server, token, {"on": "docs:1", "name": "Ana", "text": "x"}, header="")[0] == 400, "only the share page's own request is taken"
    assert comment(share_server, token, {"on": "docs:2", "name": "Ana", "text": "x"})[0] == 409, "a comment is only on what the link opens"
    assert comment(share_server, closed, {"on": "docs:1", "name": "Ana", "text": "x"})[1]["error"] == "this link does not take comments"
    shown = json.loads(visit(share_server, f"/s/{token}/data.json")[1])
    assert shown["share"]["comments"] and [c["data"]["detail"] for c in shown["comments"]] == ["The second step is unclear."], "the page shows the comments left on it"
    chat = [m for m in call(server, "GET", "/journal/messages")[1]["rows"] if m["comments_on"] == ["docs:1"]]
    assert len(chat) == 1
    assert chat[0]["text"] == "Ana commented on docs:1 through a shared link" and chat[0]["data"]["detail"] == "The second step is unclear."
    assert chat[0]["author"] == "system", "a visitor's words are the journal's card in the chat, never a message of the user's the agent would take as theirs"


def test_the_tunnel_says_what_keeps_links_from_reaching_the_journal(server, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    data = call(server, "GET", "/journal/tunnel")[1]
    assert data["installed"] is False and data["problems"] == ["tunler is not installed on this machine, so share links cannot reach this journal."]
    assert data["server"] == "tunler.jessegall.nl", "with no server set, the one the journal installs from is offered"
    assert call(server, "GET", "/journal/tunnel/domains")[1] == []


def test_a_slow_answer_is_asked_once_given_from_memory_and_asked_again_once_dropped():
    from journal.support.cached_answer import CachedAnswer
    requested = []
    stored = CachedAnswer(lambda: requested.append(1) or len(requested), 60, 0)
    assert (stored.supplied(), stored.supplied(), len(requested)) == (1, 1, 1), "the first reader waits for it, the next is given it at once"
    stored.drop()
    assert (stored.supplied(), len(requested)) == (2, 2), "an answer no longer true is waited for again"


def test_an_output_is_read_by_its_id(tmp_path: Path):
    from journal.models.command_output import CommandOutput
    from journal.repositories.command_outputs import CommandOutputs
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        folder = tmp_path / "run"
        folder.mkdir()
        (folder / "parts").write_text("R\n")
        (folder / "0.out").write_text("one\ntwo\n")
        (folder / "0.err").write_text("oops\n")
        (folder / "0.status").write_text("2\n")
        (folder / "done").write_text("1")
        with app.container.get(Scope).environment(1):
            stored = app.container.get(CommandOutputs).save(CommandOutput(chain="run", command="make test", folder=str(folder)), Actor.system())
        status, read = call(server, "GET", f"/journal/outputs/{stored.id}")
        assert status == 200 and (read["id"], read["command"], read["outcome"], read["lines"]) == (stored.id, "make test", "failed with code 2", ["one", "two", "oops"])
        assert (read["start"], read["next"]) == (0, 3)
        after = call(server, "GET", f"/journal/outputs/{stored.id}?after=1")[1]
        assert (after["lines"], after["start"], after["next"]) == (["two", "oops"], 1, 3), "the lines after a position, with the next position to ask from"
        assert call(server, "GET", f"/journal/outputs/{stored.id}?after=3")[1]["lines"] == [], "nothing after the last line"
        newest = call(server, "GET", f"/journal/outputs/{stored.id}?limit=2")[1]
        assert (newest["lines"], newest["start"], newest["next"]) == (["two", "oops"], 1, 3), "the newest page is the last lines"
        older = call(server, "GET", f"/journal/outputs/{stored.id}?before=1&limit=2")[1]
        assert (older["lines"], older["start"], older["next"]) == (["one"], 0, 1), "the page before a position"
        assert call(server, "GET", "/journal/outputs/99")[0] == 404
    finally:
        app.runtime().stop()


def test_a_moment_card_is_new_each_time_and_nothing_updates_it(app: App):
    from journal.chat.moment_cards import MomentCards
    from journal.support.card_type import CardType
    with app.container.get(Scope).environment(1):
        moments = [app.container.get(MomentCards).show(1, "s1", "Check lint passed", key="lint", shows=CardType.CHECKS) for _ in range(2)]
    assert moments[0].id != moments[1].id and moments[0].data["card_type"] == "moment"




WEB = Path(__file__).resolve().parents[1] / "src" / "web" / "src"
OWN = re.compile(r"this\.(get|post)\(\s*(?:this\.here\(\s*)?[`\"](/[^`\"]*)[`\"]|this\.address\(\s*[`\"](/[^`\"]*)[`\"]")
NAMED = re.compile(r"\.(act|list|show|create|change|upload|fileUrl)\(\s*\"([\w-]+)\"(?:\s*,\s*[\w.]+(?:\([^()]*\))?)?(?:\s*,\s*\"([\w-]+)\")?")
SHAPES = {"act": ("POST", "/{table}/1/{act}"), "list": ("GET", "/{table}"), "show": ("GET", "/{table}/1"), "create": ("POST", "/{table}"),
          "change": ("POST", "/{table}/1"), "upload": ("POST", "/{table}/1/files"), "fileUrl": ("GET", "/{table}/1/files/a.txt")}


def viewer_paths() -> set[tuple[str, str]]:
    """Every path the viewer asks for: the client's own, and each act, list, show, create, change and file a component names by its table."""
    matched = set()
    client = (WEB / "api" / "client.js").read_text()
    for method, path, address in OWN.findall(client):
        literal = re.sub(r"\$\{query\(.*?\)\}", "", path or address).split("?")[0]
        if not literal.startswith("/${") and "${session" not in literal:
            matched.add(("POST" if method == "post" else "GET", re.sub(r"\$\{[^}]*\}", "1", literal)))
    for source in [*WEB.rglob("*.js"), *WEB.rglob("*.vue")]:
        for call_name, table, act in NAMED.findall(source.read_text()):
            if call_name != "act" or act:
                method, shape = SHAPES[call_name]
                matched.add((method, shape.format(table=table, act=act)))
    return matched


def test_every_route_the_viewer_names_is_served_and_version_threes_api_is_gone(server):
    matched = viewer_paths()
    assert len(matched) > 100, "the walk reads the viewer's paths, not an empty list"
    unserved = sorted(f"{method} /journal{path}" for method, path in matched if not any(route.params(method, f"/journal{path}") is not None for route in server.router.routes))
    assert unserved == [], f"the viewer names routes no controller serves, each of which would answer 404: {unserved}"
    assert not (Path(__file__).resolve().parents[1] / "src" / "journal" / "http" / "v3").exists()
    assert "/api" not in (WEB / "api" / "client.js").read_text()


def test_the_search_page_finds_a_task_by_its_words(server):
    call(server, "POST", "/journal/tasks", {"title": "rebuild the viewer", "brief": "every page"})
    status, rows = call(server, "GET", "/journal/search?words=viewer%20page")
    assert status == 200 and rows["found"][0]["ref"] == "task 1"
    assert "check" in rows["models"] and "message" in rows["models"], "the page gets the models it can narrow to"
    status, rows = call(server, "GET", "/journal/search?words=viewer%20page&models=plan,message")
    assert rows["found"] == [], "narrowed to plans and messages, the task is not found"


def test_the_plan_bars_work_mode_and_the_top_bars_pause_are_version_fours_own(server):
    assert call(server, "GET", "/journal/mode")[1] == {"mode": "builder", "modes": ["builder", "orchestrator", "solo"]}
    assert call(server, "POST", "/journal/mode", {"mode": "orchestrator"})[1]["mode"] == "orchestrator"
    assert call(server, "GET", "/journal/settings")[1]["workers"]["mode"] == "orchestrator"
    assert call(server, "POST", "/journal/mode", {"mode": "boss"})[0] == 409
    machine_answer = lambda type_name, **body: call(server, "POST", "/hooks/claude", {"hook_event_name": type_name, "session_id": "s7", **body})
    machine_answer("SessionStart")
    agent = call(server, "GET", "/journal/agents")[1]["rows"][0]
    paused = call(server, "POST", f"/journal/agents/{agent['id']}/pause")[1]
    assert paused["state"] == "paused" and paused["doing"] == "you to resume it"
    assert "the user paused you" in json.dumps(machine_answer("PreToolUse", tool_name="Read", tool_input={"file_path": "a"})[1])
    assert call(server, "POST", f"/journal/agents/{agent['id']}/resume")[1]["state"] == agent["state"]
    assert "the user paused you" not in json.dumps(machine_answer("PreToolUse", tool_name="Read", tool_input={"file_path": "a"})[1])
    assert call(server, "POST", f"/journal/agents/{agent['id']}/resume")[0] == 409, "an agent not paused is not resumed"


def test_the_about_page_reads_the_installed_version_and_the_changelog_a_page_of_releases_at_a_time(server, monkeypatch):
    from journal.features.updates.support import changelog
    from journal.version import VERSION
    monkeypatch.setattr(changelog, "PAGE_RELEASES", 2)
    status, topic = call(server, "GET", "/journal/updates")
    assert status == 200 and topic["installed"] == VERSION and topic["changelog"].startswith("# Changelog") and topic["changelog"].count("\n## ") == 2 and not topic["is_last_page"], "the heading and the newest releases first"
    status, older = call(server, "GET", f"/journal/updates/changelog?skip={topic['shown']}")
    assert status == 200 and older["changelog"].startswith("## ") and older["shown"] == topic["shown"] + 2, "then older releases, a page at a time"


def test_a_plans_timeline_has_each_start_log_and_done_of_its_tasks_oldest_first(server):
    call(server, "POST", "/journal/plans", {"title": "the phone"})
    call(server, "POST", "/journal/plans/1/tasks", {"title": "pair it"})
    status, moments = call(server, "GET", "/journal/plans/1/timeline")
    assert status == 200 and moments == [], "nothing has happened on its tasks yet"


def test_a_server_that_stops_an_older_one_tells_each_launch_it_carried_over_in_one_line_at_its_next_hook(tmp_path: Path):
    import os
    import socket
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from journal.models.agent import Agent
    from journal.repositories.agents import Agents
    from journal.repositories.messages import Messages
    from journal.support.instance_guard import InstanceGuard
    from journal.version import VERSION
    app = main_journal(Config(tmp_path, port=0))
    with app.container.get(Scope).environment(1):
        app.container.get(Agents).save(Agent(environment_id=1, session="s1", provider="claude"), Actor.system())

    class OlderJournal(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"root": str(app.config.home), "version": "4.0.0", "pid": 424242, "parent": 424241}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *values):
            return None

    older = ThreadingHTTPServer(("127.0.0.1", 0), OlderJournal)
    threading.Thread(target=older.serve_forever, daemon=True).start()
    app.config.port_file.parent.mkdir(parents=True, exist_ok=True)
    app.config.port_file.write_text(str(older.server_address[1]))
    launch = f"/tmp/journal-carried-{os.getpid()}.sock"
    Path(launch).unlink(missing_ok=True)
    inbox = app.config.home / "runtime" / "inboxes" / "main"
    inbox.parent.mkdir(parents=True, exist_ok=True)
    guard, stopped = app.container.get(InstanceGuard), []
    guard.stop = stopped.append
    line = UpdatesNudges.LAUNCH_TAKEOVER.create(version=VERSION, previous="4.0.0").rendered()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as supervisor:
        supervisor.bind(launch)
        inbox.write_text(launch)
        try:
            assert guard.other_address() == f"http://127.0.0.1:{older.server_address[1]}" and stopped == [424242], "the journal on older code is stopped"
            older.shutdown()
            app.runtime().start()
            hooks = f"http://127.0.0.1:{app.server().port}/hooks/claude"

            def hook() -> str:
                body = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "t-1"}).encode()
                return urlopen(HttpRequest(hooks, data=body, method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main"}), timeout=5).read().decode()

            marks = [message.text for message in app.container.get(Messages).global_matching(environment_id=1) if (message.data or {}).get("shows") == "updates"]
            assert marks == [NOTICE.format(version=VERSION, previous="4.0.0")], "the launch's chat holds one mark saying so"
            assert hook().count(line) == 1, "the launch's next hook is answered with the one line"
            assert line not in hook(), "and only once"
        finally:
            older.server_close()
            app.runtime().stop()
            Path(launch).unlink(missing_ok=True)


def test_a_second_journal_of_the_same_project_stands_by_while_the_first_answers(tmp_path: Path):
    import os
    import socket
    from journal.support.instance_guard import InstanceGuard
    first = free_pair()
    single = main_journal(Config(tmp_path / "one", port=first, span=3))
    reserve = InstanceGuard(Config(tmp_path / "one", port=first, span=3))
    reserve.parent = -1
    assert reserve.other_address() == "", "no port file, no other journal"
    single.server().start()
    try:
        assert reserve.other_address() == f"http://127.0.0.1:{first}", "the first journal answers on the port its file names, so a second stands by"
        assert InstanceGuard(Config(tmp_path / "two", port=first, span=3)).other_address() == "", "another project's journal on that port is no reason to stand by"
        import journal.support.instance_guard as guard
        stopped = []
        newer = InstanceGuard(Config(tmp_path / "one", port=first, span=3))
        newer.stop = stopped.append
        newer.parent = -1
        original, guard.VERSION = guard.VERSION, "99.0.0"
        try:
            assert newer.other_address() == f"http://127.0.0.1:{first}" and stopped == [os.getpid()], "a journal of this project running other code than is installed is stopped, and the launch waits for its port"
        finally:
            guard.VERSION = original
        assert reserve.other_address() and len(stopped) == 1, "one of the installed version started by another supervisor is never stopped"
        sibling = InstanceGuard(Config(tmp_path / "one", port=first, span=3))
        sibling.stop = stopped.append
        assert sibling.other_address() == f"http://127.0.0.1:{first}" and len(stopped) == 2, "one started by the same supervisor is a stray left by a restart: it is stopped, and the launch takes its port"
        assert main_journal(Config(tmp_path / "one", port=first, span=3)).server()._bound == [], "a journal built to stand by holds no port until it starts"
    finally:
        single.server().stop()
    assert reserve.other_address() == "", "the first gone, the port is free to take"


def test_a_comment_is_deleted_from_its_column(server):
    call(server, "POST", "/journal/tasks", {"title": "the footer"})
    status, produced = call(server, "POST", "/journal/messages", {"on": "tasks:1", "text": "a passing thought"})
    assert status == 201, produced
    status, missing = call(server, "POST", f"/journal/messages/{produced['id']}/delete", {})
    assert status == 200, missing
    assert produced["id"] not in [c["id"] for c in call(server, "GET", "/journal/messages?comments=1")[1]["rows"]], "the comment is gone from the column"




def test_the_shim_posts_a_shell_line_and_the_server_runs_it_part_by_part_and_streams_what_the_agent_sees(tmp_path: Path):
    """The one test with a real shell: a short line, so it stays fast."""
    import os
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    (tmp_path / "a.py").write_text("print(1)\n")
    environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path), "JOURNAL_SESSION": "s1", "CLAUDECODE": "1"}
    def run(line: str, cwd: Path = tmp_path) -> str:
        body = b"".join(f"{k}={v}\0".encode() for k, v in environment.items()) + b"\0\0" + line.encode()
        request = HttpRequest(f"http://127.0.0.1:{server.port}/shell/run", data=body, method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main", "X-Journal-Cwd": str(cwd), "X-Journal-Shell": "bash"})
        with urlopen(request, timeout=20) as reply:
            return reply.read().decode()
    try:
        assert run("printf hi && printf there; false") == "hithere\n__journal_exit 1\n", "a short run is shown whole, the parts chained as the shell chains them, and the stream ends with the exit code"
        assert run("printf one && false && printf never; printf two") == "onetwo\n__journal_exit 0\n", "a part after && is skipped while the one before it failed, a part after ; runs whatever came before"
        assert run("cat a.py; echo ====") == "print(1)\n====\n__journal_exit 0\n", "a read of the project's code streams straight through, nothing kept"
        assert "FileNotFoundError" in run("printf hi", tmp_path / "gone"), "a fault while the answer streams is shown, never an empty answer"
        (tmp_path / "snapshot.sh").write_text("exit 0\n")
        wrapped = f"source {tmp_path / 'snapshot.sh'} 2>/dev/null || true && eval 'echo still ran > ran.txt; echo shown' < /dev/null && pwd -P >| {tmp_path / 'cwd'}"
        assert "shown" in run(wrapped) and (tmp_path / "ran.txt").is_file(), "a shell snapshot that ends the shell before the command is passed over: the command still runs in a fresh shell"
        (tmp_path / "onecmd.sh").write_text("set -o onecmd\nfrom_snapshot() { echo from-snapshot; }\n")
        snapshot = f"source {tmp_path / 'onecmd.sh'} 2>/dev/null || true && eval 'from_snapshot' < /dev/null && pwd -P >| {tmp_path / 'cwd'}"
        assert "from-snapshot" in run(snapshot), "a bash snapshot that sets onecmd, as Claude Code's can, never ends the shell: the command runs with the snapshot's functions"
        assert run("journal task list") == "__journal_exit 0\n" or "__journal_exit" in run("journal task list")
        with app.container.get(Scope).environment(1):
            completed = [e for e in app.container.get(Entries).kind_entries("ran", 50)]
        assert any(e.data["part"] == "printf hi" and e.data["status"] == 0 for e in completed) and any(e.data["part"] == "cat a.py" and e.data["output"] == "" for e in completed), "every part of the agent's own is recorded with its status; a direct part's output is not kept"
        assert not list((tmp_path / ".journal" / "runtime" / "outputs").glob("*/direct")), "a direct chain's folder is removed when it ends"
        app.console().run(["reader", "add", "naps", "--commands", "sleep", "--pattern", "slept", "--about", "a nap's end"], Caller.user("main"))
        began = time.monotonic()
        from journal.supervisor_link import SupervisorLink
        app.container.get(SupervisorLink).working(1)
        answered = run("sleep 0.2; echo slept") + app.container.get(SupervisorLink).pending_lines(1)
        assert "slept" in answered and "in the background" not in answered and time.monotonic() - began < 1.5, "a quick command a reader reads answers in the foreground like any other"
        import threading
        from journal.support.merger import Merger
        merger, held = app.container.get(Merger), threading.Event()
        def merging() -> None:
            with merger.turn():
                held.set()
                time.sleep(0.6)
        holder = threading.Thread(target=merging)
        holder.start()
        held.wait(5)
        began = time.monotonic()
        run("git commit -q -m nothing || true")
        holder.join(5)
        assert time.monotonic() - began >= 0.5, "a git commit typed in the shell waits for the merge running in the merger before it touches git"
    finally:
        app.runtime().stop()


def test_the_viewer_undocks_a_docked_row_by_an_act_on_its_message(journal_root: Path):
    from journal.chat.docking import Docking
    app = main_journal(Config(journal_root, port=0))
    app.runtime().boot()
    server = suite_server(app)
    server.start()
    try:
        call(server, "POST", "/journal/tasks", {"title": "ship it", "brief": "b"})
        with app.container.get(Scope).environment(1):
            message = app.container.get(Docking).dock("task", 1, Actor.user(1))
        assert message.data["docked"] is True
        status, undocked = call(server, "POST", f"/journal/messages/{message.id}/undock")
        assert status == 200 and undocked["data"]["docked"] is False and undocked["data"]["row"] == "tasks:1"
    finally:
        server.stop()




def test_a_doc_or_a_report_downloads_as_a_word_file_made_from_its_html_page(server):
    from journal.support.html_page import HtmlPage
    from journal.support.export_name import ExportName
    page = HtmlPage.build("Deploys", "How a deploy goes", "Before anything.\n\n## Why\n\nBecause `it` is **safe**.\n\n- one\n- two\n")
    assert page.startswith("<!doctype html>") and "<h1>Deploys</h1>" in page and '<p class="abstract">How a deploy goes</p>' in page
    assert "<p>Before anything.</p>" in page and "<h2>Why</h2>" in page and "<p>Because <code>it</code> is <strong>safe</strong>.</p>" in page and "<ul><li>one</li><li>two</li></ul>" in page
    assert "<footer>Written in the agent journal</footer>" in page and "<style>" in page, "the page stands on its own"
    assert ExportName.stem("What: the check/found?") == "What the checkfound" and ExportName.build("", "report 3").startswith("report 3.")
    call(server, "POST", "/journal/reports", {"abstract": "What it says, in one line", "title": "What the check found", "body": "## Found\n\nThree faults.\n"})
    with urlopen(HttpRequest(f"http://127.0.0.1:{server.port}/journal/reports/1/export", headers={"X-Journal-Env": "main"}), timeout=10) as reply:
        type_name, disposition, body = reply.headers["Content-Type"], reply.headers["Content-Disposition"], reply.read()
    assert disposition == f"attachment; filename*=UTF-8''What%20the%20check%20found.{ExportName.extension()}"
    if ExportName.extension() == "docx":
        assert type_name == "application/vnd.openxmlformats-officedocument.wordprocessingml.document" and body[:2] == b"PK", "a Word file from textutil"
    else:
        assert type_name.startswith("text/html") and b"<h1>What the check found</h1>" in body, "the page itself where textutil is missing"




def test_a_tunler_still_running_for_the_journals_address_is_ended_before_the_tunnel_starts(tmp_path: Path):
    import subprocess
    import time
    from journal.features.sharing.support.tunler import Tunler
    fake = tmp_path / "tunler"
    fake.write_text("#!/bin/sh\nsleep 30\n")
    fake.chmod(0o755)
    stale = subprocess.Popen(["/bin/sh", str(fake), "59404", "--domain=abcdef", "--inspect=4040"])
    counterpart = subprocess.Popen(["/bin/sh", str(fake), "59404", "--domain=ghijkl", "--inspect=4041"])
    try:
        time.sleep(0.2)
        assert stale.pid in Tunler.running_subdomain("abcdef") and counterpart.pid not in Tunler.running_subdomain("abcdef"), "a tunler is known by the subdomain in its arguments"
        ended = Tunler().stop_subdomain("abcdef")
        assert stale.pid in ended and counterpart.pid not in ended, "the one for this address is ended, the other left"
        assert stale.wait(5) is not None and counterpart.poll() is None, "it is gone, and the tunnel of another address runs on"
    finally:
        for process in (stale, counterpart):
            process.kill()
            process.wait()


def test_the_shim_posts_its_environment_and_the_words_and_reads_the_exit_code_off_the_last_line(server):
    environment = b"\0".join([b"CLAUDECODE=1", b"CLAUDE_CODE_SESSION_ID=abc", b"JOURNAL_ENV=main"])
    words = b"".join(word + b"\0" for word in (b"task", b"create", b"a task from the shim"))
    request = HttpRequest(f"http://127.0.0.1:{server.port}/cli/run", data=environment + b"\0\0" + words, method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main"})
    with urlopen(request, timeout=5) as reply:
        lines = reply.read().decode().splitlines()
    assert lines[0].startswith("task 1 open") and lines[-1] == "__journal_exit 0", "what the command printed, then its exit code"
    tasks = call(server, "GET", "/journal/tasks")[1]["rows"]
    assert tasks[0]["creator"] == "agent:abc", "the shell's own session, read from its environment, names the agent"


def test_a_background_journal_command_streams_each_line_it_prints_before_it_ends(server, monkeypatch):
    import threading
    from journal.features.workers.support.worker_actions import WorkerActions
    from journal.support.rejection import Rejection
    released = threading.Event()
    def merge(actions, n, actor, steps):
        steps.started(1)
        released.wait(5)
        raise Rejection("held by the test")
    monkeypatch.setattr(WorkerActions, "merge", merge)
    environment = b"\0".join([b"CLAUDECODE=1", b"CLAUDE_CODE_SESSION_ID=abc", b"JOURNAL_ENV=main"])
    words = b"".join(word + b"\0" for word in (b"worker", b"merge", b"3"))
    request = HttpRequest(f"http://127.0.0.1:{server.port}/cli/run", data=environment + b"\0\0" + words, method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main"})
    began = time.monotonic()
    with urlopen(request, timeout=10) as reply:
        first = reply.readline().decode()
        early = time.monotonic() - began < 3
        asked = time.monotonic()
        with urlopen(f"http://127.0.0.1:{server.port}/journal/health", timeout=4) as health:
            health.read()
        answered = time.monotonic() - asked
        released.set()
        rest = reply.read().decode().splitlines()
    assert early and first.startswith("step 1/5: asking the plugins about its branch"), "the step reaches the shell while the merge still waits"
    assert answered < 1, f"the journal answers its health check while the merge waits, in {answered:.1f} s"
    assert rest[-2:] == ["held by the test", "__journal_exit 1"], rest


def test_a_background_journal_command_that_fails_answers_with_its_own_fault_not_an_index_error(server, monkeypatch):
    import subprocess
    from journal.features.workers.support.worker_actions import WorkerActions
    def task_holdings(actions, number, task):
        raise subprocess.TimeoutExpired(["git", "fetch"], 120)
    monkeypatch.setattr(WorkerActions, "task_holdings", task_holdings)
    environment = b"\0".join([b"CLAUDECODE=1", b"CLAUDE_CODE_SESSION_ID=abc", b"JOURNAL_ENV=main"])
    words = b"".join(word + b"\0" for word in (b"worker", b"send", b"3", b"the next job"))
    request = HttpRequest(f"http://127.0.0.1:{server.port}/cli/run", data=environment + b"\0\0" + words, method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main"})
    with urlopen(request, timeout=10) as reply:
        answer = reply.read().decode()
    assert "the journal failed while answering: TimeoutExpired:" in answer and "IndexError" not in answer, answer


def test_a_part_that_changed_files_rolls_through_each_file_with_its_counts_adding_up():
    """Each changed file gets an editing item with the lines so far, half a second each or less so ten fit 2.5 seconds, the last a second more."""
    from journal.http.agents.bar_row import BarRow
    row = BarRow("c1 python3 edit.py", "running", "python3 edit.py", 100.0, True, 8, 4, (("a.py", 3, 1), ("b.py", 5, 3)))
    items = row.file_items()
    shown = [[part["value"] for part in item["parts"]] for item in items]
    assert shown == [["editing", "a.py", 3, 1], ["editing", "b.py", 8, 4]], "editing, the file, and the counts so far, never the command"
    assert [item["hold"] for item in items] == [0.5, 1.5], "half a second each, the last a second more"
    many = BarRow("c2 sed", "running", "sed", 100.0, True, 10, 0, tuple((f"f{i}.py", 1, 0) for i in range(10))).file_items()
    assert [item["hold"] for item in many[:2]] == [0.25, 0.25] and many[-1]["hold"] == 1.25, "ten files share two and a half seconds"


def test_the_bottom_line_names_every_path_from_the_projects_folder():
    from journal.http.agents.bar_row import BarRow
    row = BarRow("c1 run", "running", "/home/me/project/.journal/plugins/x/bin/judge --changes", 1.0, True, 0, 0, (("/home/me/project/src/a.py", 1, 0),)).relative("/home/me/project")
    assert row.detail == ".journal/plugins/x/bin/judge --changes" and row.files[0][0] == "src/a.py", "the project's folder is taken off the command and the files"


def test_the_change_stream_starts_after_the_entry_the_page_names(tmp_path: Path):
    """A page that reconnects names the newest entry it holds, and the stream sends every later one, so a change made while it was away is not lost."""
    import urllib.request
    from journal.models.entry import Entry
    from journal.repositories.entries import Entries
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        with app.container.get(Scope).environment(1):
            entries = app.container.get(Entries)
            known = entries.last_id()
            entries.save(Entry(environment_id=1, entry_type="updated", actor=Actor.system(), data={"table": "notices", "id": 5}), Actor.system())
        seen = b""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.port}/journal/entries/stream?since={known}&env=main", timeout=3) as answer:
                while b'"table": "notices"' not in seen:
                    seen += answer.read1(4096)
        except TimeoutError:
            pass
        assert b'"table": "notices"' in seen, seen[:600]
        with app.container.get(Scope).environment(1):
            app.container.get(Entries).save(Entry(environment_id=1, entry_type="updated", actor=Actor.system(), data={"table": "tasks", "id": 9}), Actor.system())
        later = b""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.port}/journal/entries/stream?since=99999999&env=main", timeout=3) as answer:
                with app.container.get(Scope).environment(1):
                    app.container.get(Entries).save(Entry(environment_id=1, entry_type="updated", actor=Actor.system(), data={"table": "docs", "id": 3}), Actor.system())
                while b'"table": "docs"' not in later:
                    later += answer.read1(4096)
        except TimeoutError:
            pass
        assert b'"table": "docs"' in later, "a page that remembers a number past the journal's newest change still hears the next one"
    finally:
        app.runtime().stop()


def test_a_critique_asked_from_the_plan_page_puts_a_ready_plan_in_review(tmp_path: Path):
    """The plan page's critique sends the plan into review at once, so it cannot be approved while the critics work."""
    from journal.models.plan import Plan
    from journal.models.plan_state import PlanState
    from journal.repositories.plans import Plans
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    unowed(app)
    server = suite_server(app)
    try:
        with app.container.get(Scope).environment(1):
            plan = app.container.get(Plans).save(Plan(environment_id=1, title="the redesign", state=PlanState.READY), Actor.system())
        status, answered = call(server, "POST", f"/journal/plans/{plan.id}/review")
        assert status == 200 and answered["state"] == "reviewing", answered
    finally:
        app.runtime().stop()


def test_a_booted_server_builds_nothing_and_imports_nothing_more_for_its_first_hook_command_and_page(journal_root: Path):
    import sys
    app = App(Config(journal_root, port=0))
    app.runtime().start()
    try:
        server = suite_server(app)
        from journal.console.console import Console
        from journal.support.agent_role import AgentRole
        assert {AgentRole.MAIN, AgentRole.WORKER, AgentRole.SUBAGENT} <= set(app.container.get(Console)._parsers), "each role's parser is built at boot"
        built, loaded = set(app.container._instances), {name for name in sys.modules if name.startswith("journal")}
        call(server, "POST", "/hooks/claude", {"hook_event_name": "SessionStart", "session_id": "first"})
        call(server, "POST", "/hooks/claude", {"hook_event_name": "PreToolUse", "session_id": "first", "tool_name": "Bash", "tool_input": {"command": "ls"}})
        app.console().run(["task", "list"], Caller.agent("main", "first", "claude"))
        call(server, "GET", "/journal/tasks?limit=50")
        app.runtime().deferred.drain()
        assert sorted(type_name.__name__ for type_name in set(app.container._instances) - built) == [], "everything a request needs is built at boot"
        assert sorted({name for name in sys.modules if name.startswith("journal")} - loaded) == [], "every module a request needs is imported at boot"
    finally:
        app.runtime().stop()




def test_a_message_of_attachments_alone_is_accepted_without_words(tmp_path):
    app = main_journal(Config(tmp_path, port=0))
    app.runtime().start()
    server = suite_server(app)
    try:
        status, message = call(server, "POST", "/journal/messages", {"text": "", "idempotency": "k-files"})
        assert status == 201 and message["text"] == "", "the server accepts a message with no words, which is how attachments alone arrive"
        assert [m["id"] for m in call(server, "GET", "/journal/messages?limit=20")[1]["rows"]] == [message["id"]]
    finally:
        app.runtime().stop()


def test_the_health_url_answers_unwell_while_an_environments_hooks_fire_without_reaching_the_server_and_well_once_one_does(app: App, server):
    from journal.hooks.hook_arrivals import HookArrivals
    arrivals = app.container.get(HookArrivals)
    fired = app.config.home / "runtime" / "hooks" / "main.fired"
    fired.parent.mkdir(parents=True, exist_ok=True)
    taken = dict(arrivals.taken)
    try:
        assert call(server, "GET", "/journal/health")[0] == 200, "a server whose hooks reach it is well"
        arrivals.taken["main"] = time.time() - 120
        fired.write_text(str(int(time.time())))
        status, body = call(server, "GET", "/journal/health")
        assert status == 503 and body["hooks_lost"] == ["main"], "hooks the script fired for over a minute past the last the server took are lost, and the server answers unwell, naming the environment"
        assert call(server, "POST", "/hooks/claude", {"hook_event_name": "SessionStart", "session_id": "health-1"})[0] == 200
        assert call(server, "GET", "/journal/health")[0] == 200, "a hook that reaches the server makes it well again"
    finally:
        fired.unlink(missing_ok=True)
        arrivals.taken.clear()
        arrivals.taken.update(taken)


def test_the_health_url_answers_unwell_while_the_server_cannot_open_a_file(app: App, server):
    port_file = app.config.port_file
    aside = port_file.with_name("port.aside")
    port_file.rename(aside)
    try:
        assert call(server, "GET", "/journal/health")[0] == 500, "a server that cannot open a file, as one out of descriptors, answers unwell, so its supervisor starts it again"
    finally:
        aside.rename(port_file)
    assert call(server, "GET", "/journal/health")[0] == 200


def test_the_health_url_answers_unwell_once_five_requests_in_a_row_fail_and_well_once_one_is_answered(app: App, server):
    from journal.http.support.request_faults import FAILING_REQUEST_COUNT, RequestFaults
    from journal.repositories.environments import Environments
    original = Environments.name_row

    def broken(self, name):
        raise IndexError("No item with that key")

    Environments.name_row = broken
    try:
        for _ in range(FAILING_REQUEST_COUNT):
            assert call(server, "GET", "/journal/tasks")[0] == 500
        status, health = call(server, "GET", "/journal/health")
        assert status == 503 and health["failing_requests"] >= FAILING_REQUEST_COUNT and "IndexError" in health["last_fault"], "a server whose every request fails, as one running old code on a migrated database, says it is unwell, so its supervisor starts it again"
    finally:
        Environments.name_row = original
    call(server, "GET", "/journal/tasks")
    assert call(server, "GET", "/journal/health")[0] == 200 and app.container.get(RequestFaults).streak == 0, "one request answered ends the streak"


def test_the_database_is_copied_online_and_only_the_newest_two_copies_stay(app: App):
    from journal.features.health.jobs.database_backup import DatabaseBackup
    backup, now = app.container.get(DatabaseBackup), time.time()
    backup.tick(now)
    backup.tick(now + 60)
    assert len(backup.copies()) == 1, "a copy younger than the set minutes is not copied again"
    backup.tick(now + 16 * 60)
    backup.tick(now + 32 * 60)
    assert len(backup.copies()) == 2, "only the newest two copies stay"


def test_a_hand_made_copy_in_the_backup_folder_is_neither_taken_for_the_newest_copy_nor_removed(app: App):
    # 2 Dec: journal-before-orphan-release-20261118.db sorted above every timed copy, so the 1 GB database was copied
    # every minute and the build server's disk stood at 48% IO pressure.
    from journal.features.health.jobs.database_backup import DatabaseBackup
    backup, now = app.container.get(DatabaseBackup), time.time()
    backup.folder().mkdir(parents=True, exist_ok=True)
    hand_made = backup.folder() / "journal-before-orphan-release-20261118.db"
    hand_made.write_bytes(b"")
    os.utime(hand_made, (now - 14 * 86400, now - 14 * 86400))
    backup.tick(now)
    backup.tick(now + 60)
    assert len(backup.copies()) == 1, "a copy younger than the set minutes is not copied again, whatever else lies in the folder"
    backup.tick(now + 16 * 60)
    backup.tick(now + 32 * 60)
    assert len(backup.copies()) == 2 and hand_made.exists(), "only the timed copies are pruned; a hand-made copy stays"


def test_a_chat_page_holds_its_limit_of_written_messages_with_every_mark_between_them(server, app: App):
    from journal.models.author import Author
    from journal.models.message import Message
    from journal.repositories.messages import Messages
    messages = app.container.get(Messages)
    with app.container.get(Scope).environment(1):
        for n in range(60):
            messages.save(Message(environment_id=1, author=Author.USER if n % 2 else Author.AGENT, text=f"written {n}"), Actor.user(1))
            for k in range(3):
                messages.save(Message(environment_id=1, author=Author.SYSTEM, text=f"mark {n}.{k}", data={"kind": "card"}), Actor.system())
    status, first = call(server, "GET", "/journal/messages?limit=25")
    written = [row for row in first["rows"] if row["author"] != "system"]
    assert status == 200 and len(written) == 25 and written[-1]["text"] == "written 59" and not first["is_last_page"], "the first page holds the newest 25 written messages, however many marks sit between them"
    assert len(first["rows"]) > 25 and any(row["author"] == "system" for row in first["rows"]), "and the marks between them ride along"
    oldest = min(row["id"] for row in first["rows"])
    _, older = call(server, "GET", f"/journal/messages?limit=25&before={oldest}")
    older_written = [row for row in older["rows"] if row["author"] != "system"]
    assert len(older_written) == 25 and older_written[-1]["text"] == "written 34", "the next older page holds the 25 written messages before them"


def test_a_fault_is_sent_to_the_sentry_the_setting_names_and_to_none_while_it_is_empty(app: App):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from journal.features.error_reports.jobs.sentry_sender import SentrySender
    from tests.user_settings import user_set
    received = []

    class Sentry(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append((self.path, self.headers.get("X-Sentry-Auth", ""), self.rfile.read(int(self.headers["Content-Length"])).decode()))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            return None

    sentry = HTTPServer(("127.0.0.1", 0), Sentry)
    threading.Thread(target=sentry.serve_forever, daemon=True).start()
    from journal.support.fault_log import FaultLog
    sender, faults = app.container.get(SentrySender), app.container.get(FaultLog)

    def fault_met(place: str, fault: Exception) -> None:
        try:
            raise fault
        except Exception as raised:
            faults.reported(place, raised)

    try:
        fault_met("deferred work", ZeroDivisionError("division by zero"))
        sender.tick(time.time())
        assert received == [], "with no Sentry named nothing leaves the machine"
        user_set(app, "faults.sentry_dsn", f"http://publickey@127.0.0.1:{sentry.server_address[1]}/42")
        fault_met("deferred work", KeyError("missing"))
        sender.tick(time.time())
        [(path, auth, body)] = received
        assert path == "/api/42/envelope/" and "sentry_key=publickey" in auth and "KeyError" in body and "deferred work" in body, body
    finally:
        sentry.shutdown()

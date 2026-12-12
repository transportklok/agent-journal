"""Phase four: a posted hook lands as an entry and answers 200; a blocking listener can refuse with 409; a deferred listener runs after the reply."""

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request as HttpRequest, urlopen

import pytest

from tests.suite_app import SuiteApp
from journal.app import App
from journal.config import Config
from journal.events.agent.stop import Stop
from journal.events.agent.tool_starting import ToolStarting
from journal.events.agent_listener import AgentListener
from journal.events.bus import Bus
from journal.support.decision import Decision
from journal.support.listener_queue import ListenerQueue
from journal.repositories.entries import Entries
from journal.repositories.scope import Scope
from tests.in_process import posted
from tests.user_settings import user_set
from journal.engine.engine_nudges import EngineNudges
from tests.nudge_lines import nudge_reached
from journal.events.blocking import Blocking
from journal.http.controllers.hooks import FIRING_HEADER

MAIN = 1
"""The id of main, made by the first hook: what a test reads directly, it reads there."""


class RefuseWrites(AgentListener[ToolStarting]):
    def handle(self, event):
        return Decision.refuse("no work declared") if event.call.tool == "Write" else Decision.allowed_with("carry on")


class AgentReading(AgentListener[ToolStarting]):
    def __init__(self, scope: Scope, read: list) -> None:
        self.scope, self.read = scope, read

    def handle(self, event):
        self.read.append(self.scope.agent.row_id)


class RefuseEveryStop(AgentListener[Stop]):
    def handle(self, event):
        return Decision.refuse("finish the task in hand first")


class Noted(AgentListener[ToolStarting]):
    def __init__(self):
        self.seen, self.ran = [], threading.Event()

    def handle(self, event):
        self.seen.append(event)
        self.ran.set()


@pytest.fixture(scope="module")
def boot():
    def booted(root: Path, patch: pytest.MonkeyPatch) -> App:
        app = SuiteApp(Config(root, port=0))
        app.container.get(ListenerQueue).start()
        app.server().start()
        return app
    return booted


@pytest.fixture
def app(app: App):
    with app.container.get(Scope).environment(MAIN):
        yield app


def post_hook(app, body: dict, started_ms: int = 0):
    stamp = {"X-Journal-Request-At": str(started_ms)} if started_ms else {}
    return posted(app, "/hooks/claude", body, {"X-Journal-Env": "main", **stamp})



def test_a_hook_lands_as_an_entry_and_answers_200(app: App):
    status, body = post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}})
    assert status == 200 and body == {}
    entries = app.container.get(Entries).scoped()
    assert [e.entry_type for e in entries] == ["ToolStarting"] and entries[0].actor.stamp == "agent:s1"


def test_a_blocking_listener_refuses_with_409_and_tells_with_context(app: App):
    app.container.get(Bus).add_answer_listener(ToolStarting, RefuseWrites(), Blocking.ANSWER)
    hook = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}}
    status, body = post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}})
    assert status == 409 and body["error"] == "no work declared"
    status, body = post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {}})
    assert status == 200 and body["hookSpecificOutput"]["additionalContext"] == "carry on"


def test_a_deferred_listener_runs_after_the_reply_and_never_refuses(app: App):
    noted = Noted()
    app.container.get(Bus).listen(ToolStarting, noted)
    status, _ = post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}})
    assert status == 200
    assert noted.ran.wait(2)
    assert noted.seen[0].call.tool == "Write" and noted.seen[0].session == "s1" and noted.seen[0].environment_id == 1


def held_deferred_worker(app: App) -> threading.Event:
    """Holds the deferred worker on a gate, as a stalled disk would, until the test sets it."""
    gate = threading.Event()
    app.container.get(ListenerQueue).add(lambda: gate.wait(10))
    return gate


def routed_hook(app: App, body: dict, firing: str = "") -> tuple[int, dict]:
    """A hook answered by the journal's router while the deferred worker is held, so nothing drains it first."""
    import json
    from journal.http.support.json_out import JsonOut
    from journal.http.router import Router
    from journal.http.support.request_reading import RequestReading
    from journal.http.support.identity import Identity
    head = RequestReading.head("POST", "/hooks/claude", {"Content-Type": "application/json", "X-Journal-Env": "main", **({FIRING_HEADER: firing} if firing else {})})
    answer = app.container.get(Router).route(RequestReading.read(head, json.dumps(body).encode(), app.container.get(Identity)))
    return answer.status, json.loads(JsonOut.encoded(answer.body))


def test_a_hooks_answer_is_written_into_its_entry_after_the_reply_and_a_resent_hook_still_finds_it(app: App):
    app.container.get(Bus).add_answer_listener(ToolStarting, RefuseWrites(), Blocking.ANSWER)
    gate = held_deferred_worker(app)
    write = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}}
    try:
        assert routed_hook(app, write, "f1")[0] == 409
        entry = app.container.get(Entries).scoped()[-1]
        assert entry.entry_type == "ToolStarting" and "refused" not in entry.data, "the entry is written before the answer and the answer only after the reply"
        status, body = routed_hook(app, write, "f1")
        assert status == 409 and body["error"] == "no work declared", "a hook sent again while its answer waits is answered from its entry, the waiting answer written first"
        assert len(app.container.get(Entries).scoped()) == 1, "and reaches no listener nor a second entry"
    finally:
        gate.set()
    app.container.get(ListenerQueue).drain()
    assert app.container.get(Entries).scoped()[-1].data["refused"] == "no work declared"


def test_a_sessions_waiting_answers_are_written_before_its_next_hook_is_read(app: App):
    app.container.get(Bus).add_answer_listener(Stop, RefuseEveryStop(), Blocking.ANSWER)
    gate = held_deferred_worker(app)
    try:
        routed_hook(app, {"hook_event_name": "Stop", "session_id": "s1", "stop_hook_active": False})
        stop = app.container.get(Entries).scoped()[-1]
        assert "refused" not in stop.data
        routed_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}})
        assert app.container.get(Entries).find(stop.row_id).data["refused"].startswith("finish the task in hand first"), "the next hook writes the refused stop first, so its readers count it"
    finally:
        gate.set()


def test_every_hook_kind_translates(app: App):
    for type_name in ["SessionStart", "UserPromptSubmit", "PostToolUse", "PostToolUseFailure", "PreCompact", "Stop", "SubagentStart", "SubagentStop", "MessageDisplay", "SessionEnd"]:
        assert post_hook(app, {"hook_event_name": type_name, "session_id": "s1"})[0] == 200
    assert len(app.container.get(Entries).scoped()) == 10



def test_the_deferred_worker_survives_a_failing_piece_of_work(capsys, tmp_path):
    from journal.config import Config
    from journal.support.fault_log import FaultLog
    from journal.support.listener_queue import ListenerQueue
    completed = []
    deferred = ListenerQueue(FaultLog(Config(tmp_path)))
    deferred.start()
    deferred.add(lambda: 1 / 0)
    deferred.add(lambda: completed.append("after"))
    deferred.drain()
    deferred.stop()
    assert completed == ["after"] and "ZeroDivisionError" in capsys.readouterr().err


def test_a_status_file_caught_half_written_keeps_the_last_whole_reading(tmp_path: Path):
    from journal.providers.support.context_file import ContextFile
    context = ContextFile(tmp_path)
    (tmp_path / "s1.json").write_text(json.dumps({"context_window": {"used_percentage": 40}}))
    assert context.build("s1") == 0.4
    (tmp_path / "s1.json").write_text('{"context_window": {"used_percentage": 5')
    assert context.build("s1") == 0.4, "the statusline is still writing: the last whole reading stands"
    (tmp_path / "s1.json").write_text(json.dumps({"context_window": {"used_percentage": 55}}))
    assert context.build("s1") == 0.55



def test_a_session_whose_status_has_no_plan_limits_yet_shows_the_newest_the_account_reported(tmp_path: Path):
    from journal.providers.support.context_file import ContextFile
    context = ContextFile(tmp_path)
    (tmp_path / "lead.json").write_text(json.dumps({"rate_limits": {"five_hour": {"used_percentage": 30, "resets_at": 1}}}))
    (tmp_path / "worker.json").write_text(json.dumps({"context_window": {"used_percentage": 2}}))
    assert [(w.label, w.used) for w in context.windows("worker")] == [("5h", 30)], "the limits are the account's, so a worker's session shows them too"


class Raising(AgentListener[ToolStarting]):
    def handle(self, event):
        raise RuntimeError("the guard broke")


def test_a_guard_that_raises_fails_open_and_is_reported_loudly(app: App):
    from journal.hooks.receiver import GUARD_FAILED
    from journal.repositories.messages import Messages
    from journal.events.moments.fault_moment import FaultMoment
    from journal.features.record.listeners.fault_cards import FaultCards
    app.container.get(Bus).add_answer_listener(ToolStarting, Raising(), Blocking.ANSWER)
    app.container.get(Bus).listen(FaultMoment, app.container.get(FaultCards))
    status, body = post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}})
    assert status == 200 and nudge_reached(app, body["hookSpecificOutput"]["additionalContext"], EngineNudges.GUARD_FAILED, text="Raising raised RuntimeError: the guard broke"), "the tool runs and the agent is told"
    app.container.get(ListenerQueue).drain()
    failed = [e for e in app.container.get(Entries).scoped() if e.entry_type == GUARD_FAILED]
    assert len(failed) == 1 and failed[0].data["listener"] == "Raising" and failed[0].data["event"] == "ToolStarting"
    assert any("A safety check failed, so the agent was not stopped" in m.text for m in app.container.get(Messages).scoped()), "and the user sees a card in the chat"
    said = [e for e in app.container.get(Entries).scoped() if e.entry_type == "nudge" and e.data.get("key") == "engine.guard_failed"]
    assert said, "the line is the engine's registered nudge, said through the Nudger and recorded"
    from journal.engine.nudge_registry import NudgeRegistry
    from journal.support.rejection import Rejection
    with pytest.raises(Rejection):
        app.container.get(NudgeRegistry).lookup("nowhere.unregistered")


def post_command(app, argv: list[str], headers: dict | None = None, session: str | None = None, body: dict | None = None) -> dict:
    request = HttpRequest(f"http://127.0.0.1:{app.server().port}/cli", data=json.dumps({"argv": argv, "env": "main", "session": session, **(body or {})}).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urlopen(request, timeout=5) as reply:
            return json.loads(reply.read())
    except HTTPError as error:
        return json.loads(error.read())


def test_a_command_or_a_shell_line_that_says_it_is_a_workers_must_carry_its_token(app: App):
    from journal.models.worker import Worker
    from journal.repositories.workers import Workers
    from journal.support.actor import Actor
    from journal.support.agent_token import AgentToken
    workers = app.container.get(Workers)
    with app.container.get(Scope).environment(1):
        current = workers.save(Worker(environment_id=1, name="Mr. Babbage", brief="b", token_hash=AgentToken.hashed("tok")), Actor.system())
        older = workers.save(Worker(environment_id=1, name="Mr. Pepys", brief="b"), Actor.system())
    as_worker = lambda body: post_command(app, ["memory", "list"], {"X-Journal-Env": "main"}, body=body)
    assert as_worker({"worker": current.id, "actor_token": "tok"})["code"] == 0, "a worker with its token runs"
    assert "token" in as_worker({"worker": current.id, "actor_token": "nope"})["error"] and "token" in as_worker({"worker": current.id})["error"], "a wrong or missing token is refused"
    assert as_worker({"worker": older.id})["code"] == 0, "a worker from before tokens runs as it did"
    assert post_command(app, ["worker", "report", str(older.id), "the parser is done"], {"X-Journal-Env": "main"}, body={"worker": older.id})["code"] == 0, "and reports as it did"
    completed = post_command(app, ["worker", "complete", str(older.id), "--why", "merged by hand"], {"X-Journal-Env": "main"})
    assert completed["code"] == 0 and "report is acted on" in completed["text"], "and is taken in as it was"
    assert "token" in as_worker({"worker": 0})["error"], "an actor that names a worker but no number is refused"
    raw = "JOURNAL_ENV=main\0JOURNAL_ACTOR=worker:\0\0ls\n"
    request = HttpRequest(f"http://127.0.0.1:{app.server().port}/shell/run", data=raw.encode(), method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main"})
    with urlopen(request, timeout=5) as reply:
        shown = reply.read().decode()
    assert "token" in shown and shown.rstrip().endswith("__journal_exit 1"), "the shell route runs no line for a worker that cannot prove which it is"


def test_every_way_into_the_console_checks_a_workers_kind(app: App):
    from journal.models.worker import Worker
    from journal.repositories.workers import Workers
    from journal.support.actor import Actor
    from journal.support.caller import Caller
    from journal.support.agent_token import AgentToken
    with app.container.get(Scope).environment(1):
        worker = app.container.get(Workers).save(Worker(environment_id=1, name="Mr. Babbage", brief="b", token_hash=AgentToken.hashed("tok")), Actor.system())
    from journal.events.moments.row_docked import RowDocked
    from journal.features.pins.listeners.docked_row_card import DockedRowCard
    app.container.get(Bus).listen(RowDocked, app.container.get(DockedRowCard))
    console = app.console()
    assert console.run(["alias", "add", "greet", "echo hello"], Caller.user("main")).code == 0
    assert console.run(["task", "create", "the parser"], Caller.user("main")).code == 0

    def shim(*argv: str) -> str:
        environ = f"JOURNAL_ENV=main\0JOURNAL_ACTOR=worker:{worker.id}\0JOURNAL_ACTOR_TOKEN=tok\0\0" + "".join(f"{word}\0" for word in argv)
        request = HttpRequest(f"http://127.0.0.1:{app.server().port}/cli/run", data=environ.encode(), method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main"})
        with urlopen(request, timeout=5) as reply:
            return reply.read().decode()
    assert "a worker may not run the alias journal greet" in shim("greet") and "__journal_exec" not in shim("greet"), "an alias is never a worker's"
    from journal.models.alias import Alias
    from journal.repositories.aliases import Aliases
    from journal.features.aliases.support.worker_alias_line import WorkerAliasLine
    with app.container.get(Scope).environment(1):
        app.container.get(Aliases).save(Alias(name="peek", line="echo peeked", worker_access=True), Actor.system())
    assert "__journal_exec echo peeked" in shim("peek") and "may not run" not in shim("peek"), "an alias declared for workers is a worker's to run"
    line = WorkerAliasLine(app.container.get(Workers), type("Branch", (), {"base": lambda self, worker: "development"})())
    assert line.argv(["sins", "--branch"], Caller.worker("main", worker.id, None, "claude")) == ["sins", "--branch", "development"] and line.argv(["sins", "--branch", "main"], Caller.worker("main", worker.id, None, "claude")) == ["sins", "--branch", "main"], "a bare --branch gets the worker's base and a named one is kept"
    assert "a worker may not run journal message send" in shim("message", "send", "hi"), "the shim's route checks the worker's kind"
    assert "a worker may not run journal task dock" in shim("task", "dock", "1"), "and the row verbs, which no worker is declared for"
    assert "a worker may not run journal message send" in post_command(app, ["message", "send", "hi"], {"X-Journal-Env": "main"}, body={"worker": worker.id, "actor_token": "tok"})["error"], "and so does the JSON route"
    assert console.run(["message", "send", "hi"], Caller.plugin("main", "linter")).code == 0 and console.run(["task", "dock", "1"], Caller.user("main")).code == 0, "a plugin and the user pass a verb a worker is refused"


def test_a_hook_that_stamps_its_start_has_its_elapsed_time_on_its_entry(app: App):
    import time
    post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}}, started_ms=int(time.time() * 1000) - 120)
    app.container.get(ListenerQueue).drain()
    entry = app.container.get(Entries).scoped()[-1]
    assert entry.data["hook_ms"] >= 120, "the server measures from the script's stamp to its answer, so the shell side counts too"
    post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}})
    assert "hook_ms" not in app.container.get(Entries).scoped()[-1].data, "a hook without the stamp is not measured"


def test_the_developer_numbers_are_kept_in_memory_and_written_to_no_row(app: App):
    user_set(app, "features.faults", True)
    import time
    from journal.db.connection import Connection
    connection = app.container.get(Connection)
    statements = []
    execute = connection.execute
    connection.execute = lambda sql, params=(): statements.append(sql) or execute(sql, params)
    post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}}, started_ms=int(time.time() * 1000) - 100)
    post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}}, started_ms=int(time.time() * 1000) - 300)
    app.container.get(ListenerQueue).drain()
    connection.execute = execute
    assert not [sql for sql in statements if "timings" in sql or "developer." in sql], "no statement writes a developer number"
    assert connection.one("SELECT name FROM sqlite_master WHERE name = 'timings'") is None, "and no table holds the log"
    from journal.features.faults.support.developer_tally import DeveloperTally
    stored = app.container.get(DeveloperTally).series("developer.hooks")
    assert stored["developer.hooks.count"] == 2 and stored["developer.hooks.total_ms"] >= 400 and stored["developer.hooks.slowest_ms"] >= 300, stored
    assert stored["developer.hooks.PreToolUse.count"] == 2, "a hook's time also counts under its kind"
    request = HttpRequest(f"http://127.0.0.1:{app.server().port}/journal/developer", headers={"X-Journal-Env": "main"})
    with urlopen(request, timeout=5) as reply:
        numbers = json.loads(reply.read())
    assert numbers["hooks"]["count"] == 2 and numbers["hooks"]["average_ms"] >= 200 and numbers["by_kind"]["PreToolUse"]["slowest_ms"] >= 300, numbers
    hooks = [t for t in numbers["recent"] if t["method"] == "HOOK"]
    assert [t["route"] for t in hooks][:2] == ["/hooks/PreToolUse"] * 2 and hooks[0]["time"] > 0 and any(t["route"] == "/hooks/claude" for t in numbers["recent"]), "every request is logged with its route, kind and moment, newest first, the hook's own time beside the server's"
    assert numbers["slowest"][0]["ms"] >= numbers["slowest"][-1]["ms"] and numbers["slowest"][0]["ms"] >= 300, "and listed slowest first at a click"
    reset = HttpRequest(f"http://127.0.0.1:{app.server().port}/journal/developer/reset", data=b"{}", method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main"})
    with urlopen(reset, timeout=5) as reply:
        numbers = json.loads(reply.read())
    assert numbers["hooks"]["count"] == 0 and numbers["by_kind"] == {} and numbers["recent"] == [], "a reset clears every count and the log, so the next reading starts from nothing"


BODIES = Path(__file__).with_name("hook_bodies")
EVENTS = {"SessionStart": "SessionStarted", "UserPromptSubmit": "PromptSubmitted", "PreToolUse": "ToolStarting", "PostToolUse": "ToolFinished", "PostToolUseFailure": "ToolFailed", "PreCompact": "Compacting",
          "Stop": "Stop", "SubagentStart": "SubagentStarted", "SubagentStop": "SubagentEnded", "MessageDisplay": "TurnDisplayed", "SessionEnd": "SessionEnded"}


def captured(provider: str) -> list[dict]:
    """Every hook body a real run of the provider's program sent, in order; the file is named for the program's version."""
    return [json.loads(line) for path in sorted(BODIES.glob(f"{provider}_*.jsonl")) for line in path.read_text().splitlines() if line.strip()]


def post_as(app, provider: str, body: dict, launch: str = ""):
    request = HttpRequest(f"http://127.0.0.1:{app.server().port}/hooks/{provider}", data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", "X-Journal-Env": "main", "X-Journal-Launch": launch})
    try:
        with urlopen(request, timeout=5) as reply:
            return reply.status, json.loads(reply.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.mark.parametrize("provider", sorted({path.name.split("_")[0] for path in BODIES.glob("*.jsonl")}))
def test_every_hook_a_real_run_sent_decodes_into_its_agent_event(app: App, provider: str):
    from journal.providers.providers import Providers
    bodies = [body for body in captured(provider) if not (body.get("agent_id") and body["hook_event_name"] == "PreToolUse")]
    assert {body["hook_event_name"] for body in bodies} <= {type_name.value for type_name in Providers().lookup(provider).hook_kinds}, "a real run sends only the kinds the provider wires"
    for body in bodies:
        assert post_as(app, provider, body)[0] == 200, body
    assert [entry.entry_type for entry in app.container.get(Entries).scoped()] == [EVENTS[body["hook_event_name"]] for body in bodies]


def first_calls(provider: str) -> dict:
    """The input of the first call of each tool a real run of the provider's program made, by the tool's name."""
    calls = {}
    for body in captured(provider):
        if body["hook_event_name"] == "PreToolUse":
            calls.setdefault(body["tool_name"], []).append(body["tool_input"])
    return calls


def test_each_providers_tool_calls_decode_into_the_operations_the_features_read():
    from journal.providers.claude import Claude
    from journal.providers.codex import Codex
    from journal.support.file_edit import FileEdit
    from journal.support.file_read import FileRead
    from journal.support.file_write import FileWrite
    from journal.support.undecoded_tool import UndecodedTool
    from journal.support.shell_line import ShellLine
    from journal.support.skill_load import SkillLoad
    from journal.support.subagent_dispatch import SubagentDispatch
    claude, codex = Claude(), Codex()
    calls, codex_calls = first_calls("claude"), first_calls("codex")
    ready = ShellLine("printf ready > ready.txt")
    assert claude.operation("Bash", calls["Bash"][0]) == ready and codex.operation("Bash", codex_calls["Bash"][0]).line() == ready.line(), "both programs' shell hooks are the same line"
    assert codex.operation("Bash", {"command": ["bash", "-lc", "printf ready > ready.txt"]}) == ShellLine("printf ready > ready.txt", "bash", "-lc") and codex.operation("Bash", {"command": ["git", "status", "--short"]}) == ShellLine("git status --short"), "a Codex command given as a list is one line, the shell it was handed to carried on it"
    patches = [codex.operation("apply_patch", value) for value in codex_calls["apply_patch"]]
    assert all(isinstance(op, FileEdit) for op in patches) and [op.target_paths() for op in patches] == [("/project/note2.txt",)] * 3, "a patch adding, changing or deleting a file is an edit of its path"
    patch = "*** Begin Patch\n*** Add File: new.txt\n+hi\n*** Update File: notes.txt\n@@\n-first\n+second\n*** Delete File: old.txt\n*** End Patch\n"
    assert codex.operation("apply_patch", {"command": patch}) == FileEdit(("new.txt", "notes.txt", "old.txt"), 2, 1), "and one patch of several files an edit of each, with the lines it adds and removes"
    edit, write = claude.operation("Edit", calls["Edit"][0]), claude.operation("Write", calls["Write"][0])
    assert (type(edit), edit.target_paths(), type(write), write.target_paths()) == (FileEdit, ("/project/notes.txt",), FileWrite, ("/project/new.txt",))
    assert edit.changed_lines() == (1, 1), "an edit counts the lines of its new and old text"
    assert claude.operation("Read", calls["Read"][0]) == FileRead("/project/notes.txt", False) and claude.operation("Skill", calls["Skill"][0]) == SkillLoad("greeting")
    assert claude.operation("Agent", calls["Agent"][0]) == SubagentDispatch("general-purpose", "", "Reply with one word", "reply with the word amber", False)
    assert codex.operation("collaborationspawn_agent", codex_calls["collaborationspawn_agent"][0]) == SubagentDispatch(None, None, "say_teal", None, True), "Codex's spawn names its task, carries no profile, model or readable brief, and runs in the background"
    assert claude.operation("Grep", {"pattern": "x"}) == UndecodedTool("Grep") and codex.operation("view_image", {}) == UndecodedTool("view_image"), "a tool a provider does not know is undecoded"


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_a_hold_answers_409_and_a_refused_stop_the_block_json_for_both_providers(app: App, provider: str):
    app.container.get(Bus).add_answer_listener(ToolStarting, RefuseWrites(), Blocking.ANSWER)
    app.container.get(Bus).add_answer_listener(Stop, RefuseEveryStop(), Blocking.ANSWER)
    status, body = post_as(app, provider, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write", "tool_input": {}})
    assert status == 409 and body["error"] == "no work declared"
    quiet = {"claude": {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "no work declared"}}}
    assert body.get("answer") == quiet.get(provider), "Claude is handed its own quiet deny beside the reason; Codex keeps the plain refusal"
    status, body = post_as(app, provider, {"hook_event_name": "Stop", "session_id": "s1", "stop_hook_active": False})
    assert status == 200 and body["decision"] == "block" and body["reason"].startswith("finish the task in hand first") and "continue" not in body, "a refused stop goes on working; continue:false would end a Codex turn"


def test_a_claude_subagent_dispatch_is_paired_and_counted():
    from journal.features.workers.support.subagent_entries import SubagentEntries
    rows = SubagentEntries.paired(dispatch_entries("claude", lambda body: body["hook_event_name"] in ("SessionStart", "Stop") or body.get("tool_name") == "Agent" or body["hook_event_name"].startswith("Subagent")))
    assert [(row.agent_type, row.state) for row in rows] == [("general-purpose", "done")], "dispatched, run in the background, settled when its subagent stopped"


def test_a_codex_subagent_dispatch_is_paired_and_counted_like_a_claude_one():
    from journal.features.workers.support.subagent_entries import SubagentEntries
    spawn = lambda body: body["hook_event_name"] in ("SessionStart", "SubagentStart", "Stop", "SubagentStop") or body.get("tool_name") == "collaborationspawn_agent"
    bodies = [body for body in captured("codex") if spawn(body)][:6]
    assert [body["hook_event_name"] for body in bodies] == ["SessionStart", "PreToolUse", "PostToolUse", "SubagentStart", "Stop", "SubagentStop"], "the order a real Codex run sends them in"
    running = [SubagentEntries.paired(dispatch_entries("codex", lambda body: True, bodies[:n])) for n in range(2, 7)]
    assert [sum(1 for row in rows if row.is_running()) for rows in running] == [1, 1, 1, 1, 0], "the spawn counts against the limit from its start, through the agent's own stop, until its subagent stops"
    assert running[-1][0].session == bodies[3]["agent_id"] and running[-1][0].state == "done" and running[-1][0].task == "say_teal"


def dispatch_entries(provider: str, kept, bodies: list[dict] | None = None) -> list:
    """The entries a provider's captured hooks would leave, as SubagentEntries pairs them: each body with its event's kind and its call's reading."""
    from journal.support.classification_table import ClassificationTable
    from journal.support.command_classifier import CommandClassifier
    from journal.support.command_shape import CommandShape
    from journal.support.table_schema import TableSchema
    from journal.config import Config
    from datetime import datetime, timezone
    from journal.models.entry import Entry
    from journal.providers.providers import Providers
    program, classifier = Providers().lookup(provider), CommandClassifier(table := ClassificationTable(Config.rooted(Path(__file__).parent), TableSchema()), CommandShape(table))
    entries = []
    for n, body in enumerate(body for body in (bodies or captured(provider)) if kept(body)):
        call = {"call": program.call(body["tool_name"], body["tool_input"], frozenset(), classifier).as_data()} if "tool_name" in body else {}
        entries.append(Entry(id=n + 1, environment_id=1, entry_type=EVENTS[body["hook_event_name"]], data={**body, **call}, created_at=datetime(2026, 10, 21, 12, 0, n, tzinfo=timezone.utc)))
    return entries


def test_a_main_agents_journal_command_is_never_taken_for_a_subagents_whose_shell_line_shares_its_words():
    from journal.support.announced_commands import AnnouncedCommands
    announced = AnnouncedCommands()
    announced.note("main", "s1", ("grep -n 'def resume' src/journal/features/workers/support/worker_actions.py", "journal task show 1397"))
    assert announced.claim("main", "s1", ["task", "resume", "1397"]) is None, "a subagent's read that mentions resume and 1397 is no run of journal task resume 1397"
    assert announced.claim("main", "s1", ["task", "show", "1397"]) == "", "while its own journal command is claimed as the subagent's"
    announced.note("main", "s1", ('journal message send "a reply, with words" --reply-to 4',))
    assert announced.claim("main", "s1", ["message", "send", "a reply, with words", "--reply-to", "4"]) == "", "quoted words count as one, as the shim's argv has them"


def test_a_foreground_command_kept_under_its_number_is_recorded_ended_so_no_restart_takes_it_for_cut_off(app: App):
    from journal.repositories.command_outputs import CommandOutputs
    raw = "JOURNAL_ENV=main\0\0seq 1 3000\n"
    request = HttpRequest(f"http://127.0.0.1:{app.server().port}/shell/run", data=raw.encode(), method="POST", headers={"Content-Type": "application/octet-stream", "X-Journal-Env": "main", "X-Journal-Cwd": str(app.config.root), "X-Journal-Shell": "sh"})
    with urlopen(request, timeout=10) as reply:
        shown = reply.read().decode()
    assert shown.rstrip().endswith("__journal_exit 0"), shown[-200:]
    outputs = app.container.get(CommandOutputs)
    kept = [output for output in outputs.selected_globally(outputs.query().order("id")) if "seq 1 3000" in output.command]
    assert kept and kept[-1].ended and not kept[-1].is_interrupted and kept[-1].status == 0, "the end of a foreground run is recorded as the run ends"
    assert all(output.id != kept[-1].id for output in outputs.unended()), "so the boot's cut-off seed finds nothing of it"


def test_a_listener_reads_the_hooks_agent_from_the_scope_before_the_answer_and_after_it(app: App):
    from journal.repositories.agents import Agents
    scope, read, bus = app.container.get(Scope), [], app.container.get(Bus)
    bus.add_answer_listener(ToolStarting, AgentReading(scope, read), Blocking.ANSWER)
    bus.listen(ToolStarting, AgentReading(scope, read))
    post_hook(app, {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "a.py"}})
    app.container.get(ListenerQueue).drain()
    agent = app.container.get(Agents).session_rows("s1")[0]
    assert read == [agent.row_id, agent.row_id], "the hook's agent is in the scope in the hook's thread and on the deferred worker"

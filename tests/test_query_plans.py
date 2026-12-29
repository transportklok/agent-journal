from datetime import datetime
from pathlib import Path

from journal.app import App
from journal.config import Config
from journal.db.connection import Connection
from journal.models.entry import Entry
from journal.models.phase import Phase
from journal.models.task import Task
from journal.references import events
from journal.repositories.entries import Entries
from journal.repositories.environments import Environments
from journal.repositories.links import Links
from journal.repositories.messages import Messages
from journal.repositories.plans import Plans
from journal.repositories.proofs import Proofs
from journal.repositories.scope import Scope
from journal.repositories.task_logs import TaskLogs
from journal.repositories.tasks import Tasks
from journal.repositories.test_turns import TestTurns
from journal.repositories.agents import Agents
from journal.repositories.workers import Workers
from journal.support.actor import Actor


def planned_reads(app: App, read) -> list[list[str]]:
    connection, statements, main = app.container.get(Connection), [], app.container.get(Environments).ensure("main").row_id
    raw = connection._local()
    connection.cache.cleared()
    raw.set_trace_callback(statements.append)
    with app.container.get(Scope).environment(main):
        read()
    raw.set_trace_callback(None)
    selects = [sql for sql in dict.fromkeys(statements) if sql.lstrip().upper().startswith("SELECT")]
    return [[row[3] for row in raw.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()] for sql in selects]


def is_slow(step: str) -> bool:
    return step.startswith("SCAN ") and " USING " not in step or "TEMP B-TREE" in step


def test_docked_cards_and_scoped_reads_use_indexes_and_sort_nothing(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    messages, tasks = app.container.get(Messages), app.container.get(Tasks)
    docked = planned_reads(app, lambda: messages.docked_cards(messages.main_chat()))
    assert any("messages_docked" in step for plan in docked for step in plan), f"the docked cards are read through their index: {docked}"
    scoped = planned_reads(app, lambda: tasks.unfinished_count())
    assert not [step for plan in docked + scoped for step in plan if is_slow(step)], f"no read scans a table or sorts: {docked + scoped}"


def test_session_entries_are_found_behind_newer_entries_of_other_sessions(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    entries, main = app.container.get(Entries), app.container.get(Environments).ensure("main").row_id
    with app.container.get(Scope).environment(main):
        older = entries.save(Entry(environment_id=main, entry_type=events.PROMPT_SUBMITTED, actor=Actor.agent("s1"), data={"prompt": "go on"}), Actor.system())
        for n in range(60):
            entries.save(Entry(environment_id=main, entry_type=events.PROMPT_SUBMITTED, actor=Actor.agent("s2"), data={"prompt": f"turn {n}"}), Actor.system())
        assert [entry.row_id for entry in entries.session_kind_entries(events.PROMPT_SUBMITTED, "s1")] == [older.row_id], "the session's own prompt is found behind sixty newer ones of another session"
        assert [entry.row_id for entry in entries.session_moves((events.PROMPT_SUBMITTED,), "s1")] == [older.row_id], "and so is its move"


def test_reads_by_message_kind_and_card_type_use_their_index(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    messages = app.container.get(Messages)
    kinds = planned_reads(app, lambda: messages.new_hydrations())
    assert kinds and all(any("messages_by_kind" in step for step in plan) for plan in kinds), f"a read by message kind uses its index: {kinds}"
    shown = planned_reads(app, lambda: messages.newest_moments(("workers", "worker_steps"), 20))
    assert shown and all(any("messages_by_shown" in step for step in plan) for plan in shown), f"a read by card type uses its index: {shown}"


def test_reads_of_live_agents_and_workers_use_their_index_never_a_table_scan(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    agents, workers = app.container.get(Agents), app.container.get(Workers)
    reads = {
        "agents_by_role": lambda: agents.active_main_agents(),
        "sent_agents_by_state": lambda: (workers.running_workers(), workers.queued_reviews()),
        "sent_agents_by_update": lambda: workers.changed_since(0.0),
        "sent_agents_by_session": lambda: workers.session_worker("s1"),
    }
    for index, read in reads.items():
        plans = planned_reads(app, read)
        steps = [step for plan in plans for step in plan]
        assert any(index in step for step in steps), f"{index} serves its read: {plans}"
        assert not [step for step in steps if step.startswith("SCAN agents") or step.startswith("SCAN sent_agents")], f"no read scans the agents or workers: {plans}"


def test_hourly_reads_of_replies_task_logs_and_test_turns_never_scan_a_table_or_read_message_rows(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    messages, logs, turns = app.container.get(Messages), app.container.get(TaskLogs), app.container.get(TestTurns)
    replies = planned_reads(app, lambda: messages.answered_ids(datetime(2026, 12, 3)))
    assert any("COVERING INDEX messages_by_chat_author_time" in step for plan in replies for step in plan), f"the reply targets are read from the index alone, never from the message rows: {replies}"
    reads = planned_reads(app, lambda: (logs.logs(Task(id=1, environment_id=1, title="t")), turns.waiting(), turns.running()))
    steps = [step for plan in reads for step in plan]
    assert any("task_logs_by_task" in step for step in steps) and any("test_turns_by_state" in step for step in steps), f"task logs and test turns are read through their index: {reads}"
    assert not [step for step in steps if is_slow(step)], f"no read scans a table or sorts: {reads}"


def test_links_by_either_end_workers_newest_first_and_completions_in_a_period_use_their_index(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    links, workers, tasks = app.container.get(Links), app.container.get(Workers), app.container.get(Tasks)
    task = Task(id=1, environment_id=1, title="t")
    reads = {
        "links_by_kind_target": lambda: links.sources(task, "in_plan"),
        "links_by_kind": lambda: links.targets(task, "in_plan"),
        "sent_agents_by_kind": lambda: workers.newest(workers.query()),
        "tasks_by_completion": lambda: (tasks.completed_count_since(datetime(2026, 12, 1)), tasks.recent_completions(datetime(2026, 12, 1), datetime(2026, 12, 2))),
    }
    for index, read in reads.items():
        plans = planned_reads(app, read)
        steps = [step for plan in plans for step in plan]
        assert any(index in step for step in steps), f"{index} serves its read: {plans}"
        assert not [step for step in steps if step.startswith("SCAN ")], f"no read scans a table: {plans}"


# the table statistics of the running journal on 29 Dec 2026, by which its planner chose to scan
PRODUCTION_STATISTICS = (
    ("links", "links_by_kind_target", "344844 12772 8"), ("links", "links_by_kind_id", "344844 12772 1"), ("links", "links_by_kind", "344844 12772 2"),
    ("links", "links_by_target", "344844 13"), ("links", "links_by_source", "344844 2"),
    ("messages", "messages_by_kind", "490956 245478 28880 1"), ("messages", "messages_by_environment", "490956 245478 1"), ("messages", "messages_peer_questions", "3 3 3 3 1"),
    ("sent_agents", "sent_agents_by_kind", "5007 1669 1"), ("sent_agents", "sent_agents_by_update", "5007 1669 1"), ("sent_agents", "sent_agents_by_state", "5007 1669 334 1"),
    ("tasks", "tasks_by_state", "6266 6266 1254 1"), ("tasks", "tasks_by_completion", "6266 6266 1254 2"),
    ("test_turns", "test_turns_by_state", "20472 10236 1"), ("test_turns", "test_turns_by_output", "20472 2 1"),
)


def test_the_tick_reads_of_linked_tasks_proofs_test_turns_workers_and_peer_questions_use_an_index_at_the_journals_own_size(tmp_path: Path):
    app = App(Config(tmp_path, port=0))
    raw = app.container.get(Connection)._local()
    raw.execute("ANALYZE sqlite_schema")
    raw.execute("DELETE FROM sqlite_stat1")
    raw.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)", PRODUCTION_STATISTICS)
    raw.execute("ANALYZE sqlite_schema")
    plans, proofs, turns = app.container.get(Plans), app.container.get(Proofs), app.container.get(TestTurns)
    messages, workers = app.container.get(Messages), app.container.get(Workers)
    tasks = [Task(id=number, environment_id=1, title="t") for number in (1, 2, 3)]
    reads = {
        "SEARCH tasks USING INTEGER PRIMARY KEY": lambda: plans.phase_state_counts(Phase(id=1, environment_id=1, title="p")),
        "links_by_kind_target": lambda: proofs.grouped(tasks),
        "test_turns_by_output": lambda: turns.output_turns(7),
        "sent_agents_by_update": lambda: workers.changed_since(0.0),
        "messages_peer_questions": lambda: messages.peer_questions(),
    }
    for index, read in reads.items():
        planned = planned_reads(app, read)
        steps = [step for plan in planned for step in plan]
        assert any(index in step for step in steps), f"{index} serves its read: {planned}"
        assert not [step for step in steps if step.startswith("SCAN ")], f"no read walks a whole table or a whole index: {planned}"

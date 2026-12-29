from journal.db.index import Index
from journal.db.partial_index import PartialIndex
from journal.db.query import Query
from journal.models.message import Message
from journal.repositories.entries import DISPATCHES, ENTRIES
from journal.repositories.messages import PEER_QUESTIONS

MESSAGES = Query.build(Message)

INDEXES = (
    Index("agents_by_session", "agents", "session"),
    Index("agents_by_state", "agents", "environment_id, state"),
    Index("agents_by_role", "agents", "role, environment_id, state"),
    Index("edits_by_session", "edits", "environment_id, session, time"),
    Index("entries_by_actor", "entries", "actor, id"),
    Index("entries_by_environment_actor", "entries", "environment_id, actor, id"),
    Index("entries_by_environment", "entries", "environment_id, id"),
    Index("entries_by_kind", "entries", "entry_type, id"),
    Index("entries_by_kind_actor_time", "entries", "environment_id, entry_type, actor, created_at"),
    Index("entries_by_kind_id", "entries", "environment_id, entry_type, id"),
    Index("entries_by_key", "entries", "environment_id, idempotency"),
    Index("entries_by_session_kind", "entries", f"environment_id, entry_type, {ENTRIES.expression('data->session')}, id"),
    PartialIndex("entries_dispatches", "entries", "environment_id, id", condition=DISPATCHES.clause()),
    Index("environments_key", "environments", "key", unique=True),
    Index("links_by_kind", "links", "link_type, source"),
    Index("links_by_kind_id", "links", "link_type, id"),
    Index("links_by_kind_target", "links", "link_type, target"),
    Index("links_by_source", "links", "source"),
    Index("links_by_target", "links", "target"),
    Index("messages_by_chat", "messages", "environment_id, thread, id"),
    Index("messages_by_chat_author_time", "messages", "environment_id, thread, author, created_at, session, reply_target"),
    Index("messages_by_chat_time", "messages", "environment_id, thread, created_at, id"),
    Index("messages_by_environment", "messages", "environment_id, id"),
    Index("messages_by_key", "messages", "environment_id, idempotency"),
    Index("messages_by_card_key", "messages", f"environment_id, {MESSAGES.expression('data->key')}"),
    Index("messages_by_kind", "messages", f"environment_id, {MESSAGES.expression('data->kind')}, id"),
    Index("messages_by_shown", "messages", f"environment_id, {MESSAGES.expression('data->shows')}, id"),
    Index("messages_docked", "messages", f"environment_id, thread, {MESSAGES.expression('data->docked')}, {MESSAGES.expression('data->active')}, id"),
    PartialIndex("messages_peer_questions", "messages", f"environment_id, {MESSAGES.expression('data->kind')}, {MESSAGES.expression('data->asks')}, id", condition=PEER_QUESTIONS.clause()),
    Index("messages_by_reply", "messages", "reply_target"),
    Index("messages_by_session", "messages", "session, id"),
    Index("messages_by_update", "messages", "environment_id, updated_at"),
    Index("messages_by_writer", "messages", "environment_id, creator"),
    Index("messages_unread", "messages", "environment_id, thread, author, read_at"),
    Index("outputs_by_chain", "command_outputs", "chain, id"),
    Index("sent_agents_by_kind", "sent_agents", "helper_type, id"),
    Index("sent_agents_by_state", "sent_agents", "helper_type, state, id"),
    Index("sent_agents_by_update", "sent_agents", "helper_type, updated_at"),
    Index("sent_agents_by_session", "sent_agents", "session"),
    Index("sent_agents_by_resume", "sent_agents", "resume"),
    Index("reactions_by_environment", "reactions", "environment_id, id"),
    Index("statistics_by_key", "statistics", "key"),
    Index("task_logs_by_task", "task_logs", "task_id, id"),
    Index("tasks_by_completion", "tasks", "environment_id, state, completed_at"),
    Index("tasks_by_state", "tasks", "environment_id, state, id"),
    Index("test_turns_by_state", "test_turns", "state, id"),
    Index("test_turns_by_output", "test_turns", "output, id"),
)


from datetime import datetime, timedelta

from journal.db.connection import Connection
from journal.events.bus import Bus
from journal.support.actor import Actor
from journal.db.query import Query
from journal.support.message_thread import MessageThread
from journal.models.author import Author
from journal.models.message import TERMINAL_LINE, Message
from journal.models.support.ref import Ref
from journal.repositories.links import Links
from journal.support.rejection import Rejection
from journal.repositories.reactions import Reactions
from journal.repositories.scope import Scope
from journal.repositories.repository import MATCH_ROWS, PAGE_ROWS
from journal.repositories.scoped_repository import ScopedRepository
from journal.support.time_source import TimeSource


# the most rows one page of the chat holds, its written messages and the marks between them together
CHAT_PAGE_ROWS = 400

# the newest cards of one kind looked at by a cleanup at boot
NEWEST_SHOWN = 2000
# how long a message the agent read waits for its answer; one read longer ago never holds the agent
WAITING_HOURS = 24
# the most cards docked above a chat, active or with no time to leave, which the viewer reads apart from the chat's pages, so a card older than the chat's page still shows
DOCKED_CARD_COUNT = 50


# how a message with no files keeps its files column
# the open questions of peer sessions, inlined so its text is the condition of the partial index that holds them
PEER_QUESTIONS = Query.build(Message).filter_json("data->kind", Message.PEER).filter_json("data->asks", 1).inlined()
EMPTY_FILES_VALUES = ["[]", ""]


class Messages(ScopedRepository[Message]):
    """A page of messages says whether an older written message is left; the message count is of what a person or an agent wrote, in every environment, leaving out the journal's own marks and cards."""

    ANSWERS = "answers"
    SUBJECT_LINK = "about"
    EDIT_LINK = "edited"
    COMMENT_LINK = "comments_on"
    # the rows whose comments are answered in the row itself, never filed as work, each with the word the agent's line names it by
    WRITINGS = {"docs": "doc", "reports": "report"}
    REFERENCE_LINK = "refers_to"

    model = Message

    def __init__(self, connection: Connection, bus: Bus, scope: Scope, reactions: Reactions, links: Links, time_source: TimeSource) -> None:
        super().__init__(connection, bus, scope, time_source)
        self.reactions, self.links = reactions, links

    def save(self, row: Message, actor: Actor) -> Message:
        authored = self._placed(row.authored(actor.agent_session()))
        if authored.is_new:
            self.check_chat(authored)
        return super().save(authored, actor)

    def check_chat(self, message: Message) -> None:
        if message.author == Author.SYSTEM and not message.data.get("kind"):
            raise Rejection("a system message has its kind, so the chat knows what it shows")

    def main_chat(self) -> Query:
        return self.query().filter(thread=MessageThread.MAIN)

    def agent_chat(self, session: str) -> Query:
        return self.query().filter(session=session).filter_unlisted("thread", (MessageThread.MAIN,))

    def main_voice(self) -> Query:
        return self.main_chat().filter(author=Author.AGENT).filter_present("session")

    def search(self, terms: list[str], limit: int = MATCH_ROWS, by_number: bool = False) -> list[Message]:
        chat = self.search_rows(self.main_chat(), terms, limit, by_number)
        return [*chat, *self.search_rows(self.query().filter_unlisted("thread", (MessageThread.MAIN,)), terms, limit - len(chat), by_number)] if len(chat) < limit else chat

    def with_files(self) -> list[Message]:
        return self.selected(self.query().filter_unlisted("files", EMPTY_FILES_VALUES).order_descending("id"))

    def unread(self) -> list[Message]:
        return self.selected(self.unread_query().order("id").limit(PAGE_ROWS))

    def unread_page_ids(self, count: int) -> list[int]:
        return self.selected_ids(self.unread_query().order("id").limit(count))

    def unread_count(self) -> int:
        return self.counted(self.unread_query())

    def unread_query(self) -> Query:
        return self.main_chat().filter(author=Author.USER).filter_null("read_at")

    def last_user_message(self) -> Message | None:
        return next((m for m in self.selected(self.main_chat().filter(author=Author.USER).order_descending("id").limit(20)) if not m.is_terminal_line), None)

    def unfiled_reads(self, moment: datetime) -> list[Message]:
        read = self.selected(self.main_chat().filter(author=Author.USER).filter_greater("read_at", moment).order("id"))
        return [m for m in read if not m.is_terminal_line and not any(ref.type == "tasks" for ref in self.links.targets(m, self.SUBJECT_LINK))]

    def prompt_repeats(self, text: str) -> list[Message]:
        return [message for type_name in (TERMINAL_LINE, Message.SCHEDULED_PROMPT) for message in self.selected(self.main_chat().filter(text=text).filter_json("data->kind", type_name).order("id"))]

    def unanswered(self) -> list[Message]:
        return sorted(self.selected(self.unanswered_query().without("text")), key=lambda message: message.row_id)

    def unanswered_ids(self) -> list[int]:
        return sorted(self.column_values(self.unanswered_query(), "id"))

    def unanswered_query(self) -> Query:
        window_start = self.time_source.moment() - timedelta(hours=WAITING_HOURS)
        read = self.main_chat().filter(author=Author.USER).filter_greater_equal("read_at", window_start).filter_unequal("data->kind", TERMINAL_LINE)
        answered = sorted(self.answered_ids(window_start))
        if not answered:
            return read
        answered_reads = sorted(set(self.column_values(read.filter_listed("id", answered), "read_position")))
        return read.filter_unlisted("id", answered).filter_unlisted("read_position", answered_reads)

    def answered_ids(self, window_start: datetime) -> set[int]:
        replied = set(self.column_values(self.main_voice().filter_present("reply_target").filter_greater_equal("created_at", window_start), "reply_target"))
        linked = {Ref.parse(target).id for target in self.links.column_values(self.links.query().filter(link_type=self.ANSWERS).filter_greater_equal("created_at", window_start), "target")}
        return replied | linked | self.reactions.agent_reacted_ids(window_start)

    def latest_voice(self) -> Message | None:
        return next(iter(self.selected(self.main_voice().order_descending("id").limit(1))), None)

    def answered(self, message: Message) -> bool:
        return self.first_reply(message) is not None

    def agent_reaction(self, message: Message) -> bool:
        return any(r.author == Author.AGENT for r in self.reactions.reactions(message))

    def peer_questions(self) -> list[Message]:
        questions = self.selected(PEER_QUESTIONS.order("id"))
        return [question for question in questions if not self.selected(self.query().filter_json("data->sent_to", question.data[Message.PEER]).filter_greater("id", question.id).limit(1))]

    def sent_with(self, key: str) -> list[Message]:
        return self.selected(self.query().filter(idempotency=key).order("id").limit(1))

    def posted(self, message: Message, actor: Actor) -> Message:
        return self.recorded(message.arrived(), actor)

    def call_reserved(self, message: Message, open_states: tuple[str, ...], since: datetime, actor: Actor) -> tuple[Message, bool]:
        with self.writing():
            open_calls = self.selected(self.query().filter_json("data->kind", message.data["kind"]).filter_listed("data->state", open_states).filter_greater_equal("created_at", since).order_descending("id").limit(1))
            prior = open_calls or self.sent_with(message.idempotency)
            return (prior[0], False) if prior else (self.save(message, actor), True)

    def recorded(self, message: Message, actor: Actor) -> Message:
        with self.writing():
            prior = self.sent_with(message.idempotency) if message.idempotency else []
            return prior[0] if prior else self.save(message, actor)

    def window(self, chat: Query, last: int, previous: int = 0, following: int = 0) -> list[Message]:
        return self.latest_rows(self.bounded(chat, previous, following), last)

    def message_page(self, chat: Query, count: int, previous: int = 0, following: int = 0) -> tuple[list[Message], bool]:
        query = self.bounded(chat, previous, following)
        person_messages = self.latest_rows(query.filter_unequal("author", Author.SYSTEM.value), count + 1)
        if len(person_messages) <= count:
            return self.latest_rows(query, CHAT_PAGE_ROWS), False
        oldest = person_messages[1]
        return self.latest_rows(query.filter_greater_equal("created_at", oldest.created_at.isoformat()), CHAT_PAGE_ROWS), True

    def bounded(self, chat: Query, previous: int, following: int) -> Query:
        query = chat
        if following:
            query = query.filter_greater("created_at", self.find(following).created_at.isoformat())
        if previous:
            query = query.filter_less("created_at", self.find(previous).created_at.isoformat())
        return query

    def docked_cards(self, chat: Query) -> list[Message]:
        docked = chat.filter_json("data->docked", True)
        progress_cards = self.selected(docked.filter_json("data->active", True).order_descending("id").limit(DOCKED_CARD_COUNT))
        undated_cards = self.selected(docked.filter_null("data->undock_at").order_descending("id").limit(DOCKED_CARD_COUNT))
        return sorted({card.id: card for card in progress_cards + undated_cards}.values(), key=lambda card: card.id, reverse=True)[:DOCKED_CARD_COUNT]

    def latest_rows(self, query: Query, last: int) -> list[Message]:
        return list(reversed(self.selected(query.order_descending("created_at").order_descending("id").limit(last))))

    def unviewed(self) -> int:
        return self.counted(self.main_chat().filter(author=Author.AGENT).filter_null("read_at"))

    def visitor_messages(self, share_id: int) -> list[Message]:
        return self.selected(self.query().filter_json("data->share", share_id).order("id"))

    def earliest_commit(self, time: datetime) -> list[Message]:
        return self.selected(self.query().filter_prefix("data->key", "commit:").filter_greater("created_at", time).order("id").limit(1))

    def recent_commits(self, start: datetime, end: datetime, last: int) -> list[Message]:
        return list(reversed(self.selected(self.query().filter_prefix("data->key", "commit:").filter_greater_equal("created_at", start).filter_less("created_at", end).order_descending("id").limit(last))))

    def message_count(self) -> int:
        return self.stored_matching_count(self.query().filter_listed("author", [Author.USER.value, Author.AGENT.value]))

    def keyed(self, key: str, actor: Actor) -> list[Message]:
        return self.selected(self.query().filter_json("data->key", key).filter(creator=actor))

    def active_cards(self, ids: list[int]) -> list[Message]:
        return self.selected(self.query().filter_listed("id", ids).filter_json("data->active", True))

    def with_key(self, key: str) -> list[Message]:
        return self.selected(self.query().filter_json("data->key", key))

    def keyed_all(self, key: str, actor: Actor) -> list[Message]:
        return self.selected_globally(self.query().filter_json("data->key", key).filter(creator=actor))

    def message_replies(self, message_id: int) -> list[Message]:
        return self.selected(self.main_chat().filter(reply_target=message_id).order("id"))

    def replies(self, message: Message) -> list[Message]:
        matched = self.selected(self.main_voice().filter(reply_target=message.id).order("id"))
        linked = [self.find(ref.id) for ref in self.links.sources(message, self.ANSWERS)]
        return sorted([*matched, *linked], key=lambda m: m.row_id)

    def first_reply(self, message: Message) -> Message | None:
        replies = self.replies(message)
        return replies[0] if replies else None

    def recent_replies(self, time: datetime) -> list[Message]:
        return self.selected(self.main_voice().filter_present("reply_target").filter_greater_equal("created_at", time).order("created_at").order("id"))

    def answer_times(self, time: datetime) -> dict[int, float]:
        voiced = self.selected(self.main_voice().filter_greater_equal("created_at", time).order("created_at").order("id"))
        created = {message.row_id: message.creation_time.timestamp() for message in voiced}
        answers = [*((message.reply_target, created[message.row_id]) for message in voiced if message.reply_target), *((link.target.id, created[link.source.id]) for link in self.links.model_links("source", voiced, self.ANSWERS))]
        earliest: dict[int, float] = {}
        for target, moment in answers:
            earliest[target] = min(earliest.get(target, moment), moment)
        return earliest

    def recent(self, last: int) -> list[Message]:
        return self.window(self.main_chat(), last)

    def comments_query(self) -> Query:
        return self.comment_query(self.link_query.filter(link_type=self.COMMENT_LINK))

    def row_comments(self, ref: Ref) -> list[Message]:
        return self.selected(self.comment_query(self.link_query.filter(link_type=self.COMMENT_LINK, target=str(ref))).order("id"))

    def comment_query(self, links: Query) -> Query:
        candidates = self.query().filter_alternatives(self.query().filter(author=Author.USER), self.query().filter_present("reply_target"))
        return candidates.filter_existing(links.filter_ref("source", self.query()))

    def new_hydrations(self) -> list[Message]:
        return self.selected(self.query().filter_json("data->kind", Message.HYDRATION).filter_json("data->reading_request", False).order("id"))

    def thoughts(self, session: str, last: int = 60) -> list[Message]:
        rows = self.selected(self.query().filter(creator=Actor.agent(session)).filter_json("data->kind", Message.THOUGHT).order_descending("id").limit(last))
        return list(reversed(rows))

    def read(self, message: Message, actor: Actor, tool_use: int) -> Message:
        return message if message.read_at else self.save(message.with_read_time(self.time_source.moment(), tool_use, self.commented_writing(message)), actor)

    def commented_writing(self, message: Message) -> str | None:
        writings = [f"{self.WRITINGS[ref.type]} {ref.id}" for ref in self.links.targets(message, self.COMMENT_LINK) if ref.type in self.WRITINGS]
        return writings[0] if writings else None

    def newest_session_moment(self, kind: str, session: str, key: str) -> Message | None:
        moments = self.selected(self.query().filter_json("data->shows", kind).filter(session=session).filter_present(f"data->{key}").order_descending("id").limit(1))
        return moments[0] if moments else None

    def newest_moments(self, kinds: tuple[str, ...], last: int) -> list[Message]:
        moments = [message for type_name in kinds for message in self.selected(self.query().filter_json("data->shows", type_name).order_descending("id").limit(last))]
        return sorted(moments, key=lambda message: message.id, reverse=True)[:last]

    def newest_shown(self, type_name: str) -> list[Message]:
        return self.selected(self.query().filter_json("data->shows", type_name).order_descending("id").limit(NEWEST_SHOWN))


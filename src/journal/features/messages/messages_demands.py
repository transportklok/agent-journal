from journal.engine.demand import Demand
from journal.events.agent.tool_starting import ToolStarting
from journal.events.feature_data import FeatureData
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.messages.messages_options import MessagesOptions
from journal.features.messages.messages_part import MessagesPart
from journal.features.messages.support.message_requirement import MessageRequirement
from journal.support.timeout import Timeout


def unanswered(data: FeatureData) -> MessageRequirement | None:
    messages = data.part(MessagesPart)
    return MessageRequirement(messages.unanswered, messages.unanswered_files) if messages.unanswered else None


def unread(data: FeatureData) -> MessageRequirement | None:
    messages = data.part(MessagesPart)
    return MessageRequirement(messages.unread) if messages.unread else None


def unread_since(data: FeatureData) -> MessageRequirement | None:
    messages = data.part(MessagesPart)
    return MessageRequirement(messages.unread, arrived_at=messages.unread_since) if messages.unread else None


READING_NOUNS = frozenset({"message"})
ANSWERING_NOUNS = frozenset({"message", "ask", "stuck", "task", "plan", "search"})


def answering_command(event: ToolStarting) -> bool:
    """A journal command that answers the user, files or reads the work the message asks for, or says why it cannot: the rest, the workers and outputs an orchestrator drives, wait once the answer is due."""
    return all(part.journal_noun in ANSWERING_NOUNS for part in event.call.parts if part.is_journal)


def reading_command(event: ToolStarting) -> bool:
    """A journal message command, the read above all: once a message waits past the deadline unread, it alone goes through."""
    return all(part.journal_noun in READING_NOUNS for part in event.call.parts if part.is_journal)


def answer_exemption(event: ToolStarting, requirement: MessageRequirement) -> bool:
    return any(path.startswith(folder) for path in event.call.read_paths for folder in requirement.folders)


# a span no agent spends: the read hold comes from its deadline alone, and it never counts down in the agent's lines
NEVER_SPENT = 10**9


class MessagesDemands:
    """What the messages feature demands of the agent: a message read is answered before its span runs out, every tool but reads of the message's files then refused; an unread message is read before its span runs out, its writes then refused, and once it waits unread past the deadline every tool but a journal message command; on 2 Dec the orchestrator went on for three and a half minutes of journal commands with the user's message unread."""

    REPLY = Demand(
        key="messages.reply",
        requirement=unanswered,
        line=lambda requirement, balance: MessagesNudges.unanswered_countdown(requirement.numbers, balance),
        refusal=lambda requirement: MessagesNudges.UNANSWERED_TOOL_BLOCK.create(messages=requirement.listing()),
        exemption=answer_exemption,
        span=lambda settings: Timeout.tool_uses(settings.integer(MessagesOptions.TOOL_BLOCK_LIMIT)),
        block_scope=lambda event: True,
        silence=lambda settings: Timeout.tool_uses(settings.integer(MessagesOptions.ANSWER_REQUEST_LIMIT)),
        deadline=lambda settings: settings.integer(MessagesOptions.ANSWER_DEADLINE),
        journal_exemption=answering_command,
    )
    READ = Demand(
        key="messages.read",
        requirement=unread,
        line=lambda requirement, balance: MessagesNudges.inbox_countdown(requirement.numbers, balance),
        refusal=lambda requirement: MessagesNudges.INBOX_EDIT_BLOCK.create(count=len(requirement.numbers)),
        exemption=lambda event, requirement: False,
        span=lambda settings: Timeout.tool_uses(settings.integer(MessagesOptions.EDIT_BLOCK_LIMIT)),
        block_scope=lambda event: bool(event.call.writes),
    )
    READ_DUE = Demand(
        key="messages.read_due",
        requirement=unread_since,
        line=lambda requirement, balance: MessagesNudges.inbox_countdown(requirement.numbers, balance),
        refusal=lambda requirement: MessagesNudges.UNREAD_TOOL_BLOCK.create(messages=", ".join(str(n) for n in requirement.numbers)),
        exemption=lambda event, requirement: False,
        span=lambda settings: Timeout.tool_uses(NEVER_SPENT),
        block_scope=lambda event: True,
        silence=lambda settings: Timeout.tool_uses(NEVER_SPENT),
        deadline=lambda settings: settings.integer(MessagesOptions.ANSWER_DEADLINE),
        journal_exemption=reading_command,
        arisen_at=lambda requirement: requirement.arrived_at,
    )

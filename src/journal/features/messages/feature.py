from journal.events.blocking import Blocking
from journal.support.card_family import CardFamily
from journal.support.card_type_entry import CardTypeEntry
from journal.support.card_type_catalogue import WORK
from journal.support.card_type import CardType
from journal.events.rows.message_arrived import MessageArrived
from journal.features.feature import Feature
from journal.features.messages.support.messages_data_reader import MessagesDataReader
from journal.features.messages.support.messages_data import MessagesData
from journal.features.messages.messages_conduct import MessagesConduct
from journal.features.messages.listeners.record_typed_prompt import RecordTypedPrompt
from journal.features.messages.listeners.record_peer_message import RecordPeerMessage
from journal.features.messages.listeners.outgoing_message_record import OutgoingMessageRecord
from journal.features.messages.listeners.transcript_scan import TranscriptScan
from journal.features.messages.commands.message_command import MessageCommand
from journal.features.messages.listeners.deliver_message import DeliverMessage
from journal.features.messages.listeners.start_inbox_delivery import StartInboxDelivery
from journal.features.messages.listeners.task_mention_links import TaskMentionLinks
from journal.features.messages.listeners.created_row_cause import CreatedRowCause
from journal.features.messages.listeners.edited_row_cause import EditedRowCause
from journal.features.messages.listeners.dump_item_card import DumpItemCard
from journal.features.messages.listeners.receipt_link_removal import ReceiptLinkRemoval
from journal.features.messages.support.receipt_process_card import ReceiptProcessCard
from journal.features.messages.listeners.inbox_arrival_card import InboxArrivalCard
from journal.features.messages.listeners.record_turn import RecordTurn
from journal.support.skill import Skill
from journal.features.messages.messages_part import MessagesPart
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.messages.messages_options import MessagesOptions
from journal.features.messages.messages_demands import MessagesDemands
from journal.features.messages.listeners.unlinked_number_record import UnlinkedNumberRecord
from journal.features.pins.support.pin_and_button_text import PinAndButtonText


class Messages(Feature[MessagesData]):
    name = MessagesPart.name
    card_families = (CardFamily("filed", "Tasks created from your messages", "inbox", WORK),)
    card_types = (CardTypeEntry(CardType.FILED, "Filed from your messages", "filed", turns=("receipt",)),)
    title = "Messages"
    help = "A new message is named to the agent by its number, at once and again at start, at a prompt and at a stop; it reads it with the CLI and answers it first."
    commands = (MessageCommand,)
    demands = (MessagesDemands.REPLY, MessagesDemands.READ, MessagesDemands.READ_DUE)
    options = (MessagesOptions.ANSWER_REQUEST_LIMIT, MessagesOptions.TOOL_BLOCK_LIMIT, MessagesOptions.ANSWER_DEADLINE, MessagesOptions.EDIT_BLOCK_LIMIT, MessagesOptions.TRANSCRIPT_SCAN_DELAY)
    process_cards = (ReceiptProcessCard,)
    answer_listeners = ((RecordTurn, Blocking.NEXT_DECISION), (StartInboxDelivery, Blocking.ANSWER), (CreatedRowCause, Blocking.NEXT_DECISION))
    listeners = (UnlinkedNumberRecord, InboxArrivalCard, TranscriptScan, RecordTypedPrompt, RecordPeerMessage, OutgoingMessageRecord, TaskMentionLinks, EditedRowCause, DumpItemCard, ReceiptLinkRemoval, DeliverMessage)
    data = (MessagesDataReader,)
    conduct = (MessagesConduct,)

    nudges = (MessagesNudges.RETIRED_TAGS, MessagesNudges.UNLINKED_NUMBERS, MessagesNudges.MISSING_ROWS, MessagesNudges.PEER_QUESTION, MessagesNudges.NEW_MESSAGE, MessagesNudges.NEW_MESSAGES, MessagesNudges.UNREAD_MESSAGES, MessagesNudges.USER_REACTION, MessagesNudges.EMOJI_REPLY, MessagesNudges.INBOX_EDIT_BLOCK, MessagesNudges.UNANSWERED_MESSAGES, MessagesNudges.UNANSWERED_TOOL_BLOCK, MessagesNudges.UNREAD_TOOL_BLOCK, MessagesNudges.FULL_MESSAGE_READ, MessagesNudges.REPLY_REPEAT_WARNING, MessagesNudges.REPLY_CLOSING_WORDS, MessagesNudges.MESSAGE_READ, MessagesNudges.REPLY_COMMAND, MessagesNudges.COMMENT_READ, MessagesNudges.INBOX_COUNTDOWN, MessagesNudges.INBOX_LAST_USE, MessagesNudges.UNANSWERED_COUNTDOWN, MessagesNudges.UNANSWERED_LAST_USE)

    skill = Skill("messages", "Read and answer the user's messages and ask the user questions; read at the start of every session, with the journal and etiquette skills", """
# Messages

The user sends messages; you answer them before anything else.

- Read a message whole: `journal message read N` on its own; a read piped into head, tail or grep is refused.
- The journal names a message by its number, never its text: `new message 4`, `new messages 4, 5, 6`, or past three
  `7 messages unread: journal message unread`.
- `journal message read N` shows one and marks it read; `journal message unread` shows every unread one and marks them read.
- Answer each message at once, before the work it led to, because you were asked.
- Reply with `journal message send '<text>' --reply-to N`, single-quoted, then go on with the work in the same turn:
  `journal message send 'The footer now names the shop; it ships with the next release.' --reply-to 412`.
- Never write a reply as your turn's closing text: it ends the turn, so the work you meant to do next never happens.
- End a turn with the reply when you reply last: words after it in the same turn are not sent, and the stop says so.
- Every message read is steering, which you follow, or something to do, which you file as a task from it
  (the tasks skill), so the chat shows the task above the message.
- A comment on a document or report is neither: answer it and write what it asks into that document or report, as a
  change, a section or an open question; it becomes work only when the user asks for it.
- Write a number that names a row with its kind, task 3399 or plan 1032, so the chat links it.
- A message of yours with a number and no kind is pointed out once: fix it with `journal message amend-links <n> <kind>
  [<kind>...]`, the kinds in the order the numbers appear, or one kind for all.
- Acknowledge a message that needs nothing more ("ok", "thanks", "continue") with a reaction, not words:
  `journal message react N "👍"`, 🙏 for thanks; the same reaction again takes it off.
- Act on the user's reaction to a message when it asks for something, and never mention it.
- A turn of yours that is only a reaction is not posted.
- An unread inbox is named again every third tool use; after five reminders the next write waits until you read it.
- A message you read and leave unanswered holds your next tool call that is not a journal command or a look at its
  files: a word first, then the work. A reaction answers it too.
- `read due, message N: K` and `reply due, message N: K` count the tool uses K left before that wait.
- `journal message recent` shows the latest messages; after a compaction the overview, which the journal skill teaches,
  shows them among what is in flight.
- Name a picture in a message once you have looked: `journal message tag <n> <file> "<what it shows>"`.
- A turn that only answers a journal line and changes nothing stays out of the chat by itself.
- Say in the chat only what the user needs to know.
- `journal message list` shows the thread, unread ones marked with `*`.
- A message from another session's agent reaches the chat as that agent's: read it at once and act on it as steering.
- Answer another agent, with SendMessage to it, only when it asks a question, so two agents never answer each other endlessly.

## Questions

A choice only the user can make is asked as a question, not written into a reply.

- `journal question ask "<the question>" --options "a" "b" "c" --recommend "b"`, each choice quoted on its own so a comma stays inside it; you are then waiting, and stopping is fine.
- Give your recommendation whenever you have one: `--recommend` names it word for word as one of the options, and it is put first and marked for the user.
- Each option names who acts, the agent or the user, never I, we or you, which the reader cannot place.
- The answer arrives as a line naming `journal question show <n>`: read it there, in full, with the messages linked to it,
  and act on it. A reply from the user in the chat answers it too.
- `journal question list` shows what is open. Never offer choices in prose and continue; ask.

## Pins and buttons

""" + PinAndButtonText.BULLETS + """- When the user must open a web address outside the journal, start something there or send a form to one, put a
  button under your message instead of asking them to visit it.
- Never build a page of your own just to hold a button.
- `--button 'Open the app settings|https://github.com/settings/apps|opens the settings in a new tab'` opens an address.
- `--form-button 'Create the app|<address>|sends the manifest to GitHub|manifest=<json>'` posts the hidden fields to it,
  as GitHub's app manifest flow takes one.
- A button's label says what happens, and its third part a line on it.
- Never a button for a journal row: task 12 or plan 3 written in the text is a link already.
""", keywords=('message', 'messages', 'inbox', 'reply', 'question', 'questions'), required_states=('waiting',), commands=('message', 'question'), events=(MessageArrived,))

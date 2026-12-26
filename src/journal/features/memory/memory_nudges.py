from journal.engine.nudge import Nudge
from journal.support.timeout import Timeout


YEAR_SECONDS = 365 * 86400.0


class MemoryNudges:
    CONTEXT_DECISION = Nudge("memory", "decide_at_the_mark", "writes wait at {{percent}}%: keep, raise or correct {{count}} memories, never lower one; or `journal memory skip \"<why>\"`", "", repeat=Timeout.seconds(0))
    DECISION_EDIT_BLOCK = Nudge("memory", "write_held_until_decided", "writes wait until you weigh your memories: `journal memory weigh <numbers> <weights>` or `journal memory skip \"<why>\"`", "")
    UNDECIDED_STOP = Nudge("memory", "stopped_at_mark", "stop held at {{percent}}% of context: `journal memory weigh <numbers> <weights>` or `journal memory skip \"<why>\"`", "", repeat=Timeout.seconds(0))
    CHECK_STALE_MEMORY = Nudge("memory", "check_stale_memory", "memories {{stale|cap=25}} are {{stale_after}}+ days old", "remove what is no longer true: `journal memory remove <numbers>`", repeat=Timeout.seconds(86400))
    RULE_SCOPE_QUESTION = Nudge("memory", "does_the_rule_apply_project_wide", "if rule {{n}} does not apply to the whole project, delete it and record a fact or a reminder instead", "")
    REMINDER_REPEATED = Nudge("memory", "reminder_repeated", "reminder {{n}}, again: {{text|cap=600}}", repeat=Timeout.seconds(0), longest_characters=632, longest_reason="it contains the reminder the user wrote")
    REMINDER_DUE = Nudge("memory", "reminder_due", "reminder {{n}} is due: {{text|cap=600}}", repeat=Timeout.seconds(YEAR_SECONDS), longest_characters=632, longest_reason="it contains the reminder the user wrote")
    MEMORY_TRIGGERED = Nudge("memory", "memory_for_this_moment", "{{noun}} {{n}} applies now: `journal {{noun}} read {{n}}`", repeat=Timeout.seconds(0))
    WORKER_RULES = Nudge("memory", "rules_shown_at_clock_in", "the project's rules, newest first, each by its number and first sentence; read one whole with `journal rule read <n>` before work it touches: {{rules|cap=16000}}", repeat=Timeout.seconds(0), longest_characters=16160, longest_reason="it lists every rule at a worker's clock-in, one sentence each")
    WORKER_MEMORIES = Nudge("memory", "memories_shown_at_clock_in", "your memories: {{memories|cap=3000}}", "`journal memory weigh <numbers> <weights>` or `journal memory remove <numbers>`", repeat=Timeout.seconds(0), longest_characters=3107, longest_reason="it lists a worker's memories at its clock-in")
    MEMORY_READ_REQUEST = Nudge("memory", "memory_whispered_back", "{{noun}} {{n}} is about this and not in your context: `journal {{noun}} read {{n}}`", repeat=Timeout.seconds(YEAR_SECONDS))

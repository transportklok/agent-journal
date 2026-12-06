from datetime import datetime, timedelta

from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.brief_text import BriefText
from journal.models.plan_state import PlanState
from journal.models.task import Task
from journal.repositories.checks import Checks
from journal.repositories.environments import Environments
from journal.repositories.messages import Messages
from journal.repositories.notices import Notices
from journal.repositories.plans import Plans
from journal.repositories.questions import Questions
from journal.repositories.rules import Rules
from journal.repositories.setting_rows import SettingRows
from journal.repositories.task_logs import TaskLogs
from journal.repositories.tasks import Tasks
from journal.repositories.workers import Workers
from journal.support.masks import Masks
from journal.support.time_source import TimeSource

LINE = 120
LONG_LINE = 130
BLOCKED_MOST = 8
FINISHED_MOST = 10
DECISIONS_MOST = 8
RULES_MOST = 10
MESSAGES_MOST = 6
QUESTIONS_MOST = 18
INCIDENTS_MOST = 10
RELEASE_WORDS = ("release", "hotfix")
NONE = "- none"

BRIEFING = """# Journal briefing

Everything the journal has going on as of {now:%A %d %B %Y, %H:%M} UTC, for Journal Voice to answer from. It carries no
secret and no repository content. For anything deeper, ask the journal.

## Work in hand
{in_hand}

## Plans
{plans}

## Waiting on you
{waiting}

## Blocked tasks
{blocked}

## Open tasks
{open}

## Finished recently
{finished}

## Recent decisions
{decisions}

## Rules
{rules}

## Releases and environments
{releases}

## Incidents today
{incidents}
"""


class CallBriefing:
    """The Markdown briefing Journal Voice answers from, built from the journal record: the work in hand, plans, what waits on the user, blocked, open and finished tasks, decisions, rules, releases and the day's incidents, every secret value masked."""

    def __init__(self, tasks: Tasks, logs: TaskLogs, workers: Workers, plans: Plans, questions: Questions, messages: Messages, rules: Rules, environments: Environments, checks: Checks, notices: Notices, settings: SettingRows, masks: Masks, time_source: TimeSource) -> None:
        self.tasks, self.logs, self.workers, self.plans, self.questions, self.messages = tasks, logs, workers, plans, questions, messages
        self.rules, self.environments, self.checks, self.notices = rules, environments, checks, notices
        self.settings, self.masks, self.time_source = settings, masks, time_source

    def text(self) -> str:
        now = self.time_source.moment()
        since = now - timedelta(days=self.settings.integer(CallsOptions.RECENT_DAYS))
        briefing = BRIEFING.format(now=now, in_hand=self.listed(self.in_hand()), plans=self.listed(self.plan_lines(since)), waiting=self.listed(self.waiting()),
                                   blocked=self.listed([self.task_line(t, f"blocked: {self.tasks.reason(t)}") for t in self.tasks.blocked_tasks()[-BLOCKED_MOST:]]),
                                   open=self.listed([self.task_line(t, "open") for t in self.tasks.open_tasks()]),
                                   finished=self.listed([self.task_line(t, f"done {t.completed_at:%d %b %H:%M}") for t in self.tasks.completed_since(since, FINISHED_MOST)]),
                                   decisions=self.listed([f"- {BriefText.cut(q.text, LINE)} Answer: {BriefText.cut(q.answer or '', LONG_LINE)}" for q in self.questions.answered_since(since, DECISIONS_MOST)]),
                                   rules=self.listed([f"- {BriefText.cut(r.text, LINE)}" for r in self.rules.all()[-RULES_MOST:]]),
                                   releases=self.listed(self.releases(since)), incidents=self.listed(self.incidents(now)))
        return self.masks.masked((briefing,))[0]

    def in_hand(self) -> list[str]:
        started = self.tasks.started_tasks()
        holders = self.workers.containing({t.id for t in started})
        return [self.task_line(t, f"started, {f'worker {holders[t.id].id} {holders[t.id].name}' if t.id in holders else 'the main agent'}") + self.last_log(t) for t in started]

    def last_log(self, task: Task) -> str:
        logs = self.logs.logs(task)
        return f"; last: {BriefText.cut(logs[-1].line, LONG_LINE)}" if logs else ""

    def plan_lines(self, since: datetime) -> list[str]:
        unclosed = [f"- plan {p.id} {BriefText.cut(p.title, LINE)} ({p.state}, {self.plans.remaining_count(p)} of {self.plans.task_count(p)} tasks left)" for p in self.plans.unclosed_plans() if p.state != PlanState.BLOCKED]
        blocked = [f"- plan {p.id} {BriefText.cut(p.title, LINE)} (blocked: {BriefText.cut(self.tasks.reason(p), LINE)})" for p in self.plans.unclosed_plans() if p.state == PlanState.BLOCKED][-BLOCKED_MOST:]
        return [*unclosed, *blocked, *[f"- plan {p.id} {BriefText.cut(p.title, LINE)} (done)" for p in self.plans.finished_since(since, FINISHED_MOST)]]

    def waiting(self) -> list[str]:
        questions = [f"- question {q.id}: {BriefText.cut(q.text, LINE)}" for q in self.questions.open()[-QUESTIONS_MOST:]]
        waiting = sorted({m.id: m for m in [*self.messages.unread(), *self.messages.unanswered()]}.values(), key=lambda m: m.id)
        return [*questions, *[f"- your message {m.id}, not answered yet: {BriefText.cut(m.text, LINE)}" for m in waiting[-MESSAGES_MOST:]]]

    def releases(self, since: datetime) -> list[str]:
        rows = [*self.tasks.started_tasks(), *self.tasks.open_tasks(), *self.tasks.blocked_tasks(), *self.tasks.completed_since(since, FINISHED_MOST)]
        named = [self.task_line(t, str(t.state)) for t in rows if any(word in t.title.lower() for word in RELEASE_WORDS)]
        return [*[f"- environment {e.name}" + (f" on {e.branch}" if e.branch else "") for e in self.environments.all()], *named[-BLOCKED_MOST:]]

    def incidents(self, now: datetime) -> list[str]:
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        failed = [f"- check {c.id} {BriefText.cut(c.title, LINE)} failed at {c.last_run_at:%H:%M}" for c in self.checks.all() if c.last_passed is False and not c.is_retired and c.last_run_at and c.last_run_at >= day]
        notices = [f"- notice: {BriefText.cut(n.title, LINE)}" for n in self.notices.open_scoped()]
        return [*failed, *notices][-INCIDENTS_MOST:]

    @staticmethod
    def task_line(task: Task, state: str) -> str:
        return f"- task {task.id} {BriefText.cut(task.title, LINE)} ({state})"

    @staticmethod
    def listed(lines: list[str]) -> str:
        return "\n".join(lines) if lines else NONE

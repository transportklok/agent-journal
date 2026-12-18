from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from journal.support.actor import Actor

from journal.models.command_output import CommandOutput
from journal.support.missing_row import MissingRow
from journal.repositories.scoped_repository import ScopedRepository
from journal.support.heartbeat import Heartbeat

# the most runs of one command read to find the longest of them
RUN_HISTORY = 50


class CommandOutputs(ScopedRepository[CommandOutput]):
    model = CommandOutput

    def chain_output(self, chain: str) -> CommandOutput:
        rows = self.selected_globally(self.query().filter(chain=chain).order("id"))
        if not rows:
            raise MissingRow(self.table, chain)
        return rows[-1]

    def tree_runs(self, folder: str) -> list[CommandOutput]:
        query = self.query()
        cd_prefixes = [query.filter_prefix("command", f"{lead}cd {quote}{folder}") for lead in ("", "(") for quote in ("", '"', "'")]
        return self.selected(query.filter_alternatives(query.filter_prefix("ran_in", folder), *cd_prefixes).order("id"))

    def folder_runs(self, folder: str) -> list[CommandOutput]:
        return self.selected(self.query().filter(ran_in=folder).order_descending("id"))

    def background(self, session: str) -> list[CommandOutput]:
        return [o for o in self.selected(self.query().filter(session=session, moved=True, ended=False).order("id")) if self.is_running(Path(o.folder))]

    def creator_outputs(self, creator: Actor) -> list[CommandOutput]:
        return self.selected(self.query().filter(creator=creator, ended=True).order("id"))

    def unfinished(self, creator: Actor) -> list[CommandOutput]:
        return self.selected(self.query().filter(creator=creator, moved=True, ended=False).order("id"))

    def recent_moves(self, session: str | None, count: int) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, moved=True).order_descending("id").limit(count))

    def latest(self, count: int) -> list[CommandOutput]:
        return self.selected(self.query().order_descending("id").limit(count))

    def backgrounded(self, session: str | None) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, moved=True).order("id"))

    def prefix_runs(self, prefix: str) -> list[CommandOutput]:
        return self.selected(self.query().filter(ended=False).filter_prefix("command", prefix).order("id"))

    def session_runs(self, sessions: list[str]) -> list[CommandOutput]:
        return self.selected(self.query().filter(ended=False).filter_listed("session", sessions).order("id")) if sessions else []

    def unended_outputs(self, numbers: list[int]) -> list[CommandOutput]:
        return [output for output in (self.find(number) for number in numbers) if not output.ended]

    def active_outputs(self, environment_id: int, excluded_folder: str) -> list[CommandOutput]:
        return [output for output in self.running(environment_id) if output.folder != excluded_folder]

    def running(self, environment_id: int) -> list[CommandOutput]:
        query = self.query().filter(environment_id=environment_id, ended=False).order("id")
        return [o for o in self.selected_globally(query) if self.is_running(Path(o.folder))]

    def running_session_outputs(self, environment_id: int, session: str) -> list[CommandOutput]:
        query = self.query().filter(environment_id=environment_id, ended=False, session=session).order("id")
        return [o for o in self.selected_globally(query) if self.is_running(Path(o.folder))]

    def unended_among(self, ids: list[int]) -> set[int]:
        return {output.row_id for output in self.selected_globally(self.query().filter_listed("id", tuple(ids))) if not output.ended} if ids else set()

    def running_among(self, ids: list[int]) -> list[CommandOutput]:
        return [output for output in self.selected_globally(self.query().filter_listed("id", tuple(ids))) if self.is_running(Path(output.folder))] if ids else []

    def stopped_outputs(self) -> list[CommandOutput]:
        return [output for output in self.selected(self.query().filter(ended=False).order("id")) if not self.is_running(Path(output.folder))]

    def unended(self) -> list[CommandOutput]:
        return self.selected_globally(self.query().filter(ended=False).order("id"))

    def unended_accepted(self, accepts: Callable[[CommandOutput], bool]) -> list[CommandOutput]:
        return [output for output in self.unended() if accepts(output)]

    def watch(self, output: CommandOutput, reader: str, title: str, actor: Actor) -> CommandOutput:
        for watched in self.watched(output.session):
            self.save(watched.unwatched(), actor)
        return self.save(output.watched(reader, title), actor)

    def ended_run_results(self, prefixes: tuple[str, ...], count: int, upper_id: int) -> list[CommandOutput]:
        query = self.query().filter(ended=True)
        query = query.filter_less("id", upper_id) if upper_id else query
        runs = query.filter_alternatives(*(self.query().filter_prefix("command", prefix) for prefix in prefixes))
        return self.selected(runs.with_columns("command", "status", "updated_at").order_descending("id").limit(count))

    def started_with(self, prefix: str) -> list[CommandOutput]:
        return self.selected(self.query().filter_prefix("command", prefix).order("id"))

    def longest_run_seconds(self, command: str) -> float:
        return max((run.run_seconds() for run in self.selected(self.query().filter(command=command, ended=True).order_descending("id").limit(RUN_HISTORY))), default=0.0)

    def last_run(self, command: str) -> CommandOutput | None:
        rows = self.selected(self.query().filter(command=command, ended=True).order_descending("id").limit(1))
        return rows[0] if rows else None

    def previous_run(self, output: CommandOutput) -> CommandOutput | None:
        rows = self.selected(self.query().filter(command=output.command, ended=True).filter_less("id", output.row_id).order_descending("id").limit(1))
        return rows[0] if rows else None

    def previous_passing_run(self, output: CommandOutput) -> CommandOutput | None:
        rows = self.selected(self.query().filter(command=output.command, ended=True, status=0).filter_less("id", output.row_id).order_descending("id").limit(1))
        return rows[0] if rows else None

    def reader_outputs(self, reader: str, last: int = 50) -> list[CommandOutput]:
        return self.selected(self.query().filter(watch_reader=reader).order_descending("id").limit(last))

    def reader_run_counts(self) -> dict[str, int]:
        return self.grouped_counts(self.query().filter(moved=True), "watch_reader")

    def part_run_count(self, part: str, earliest: datetime) -> int:
        return self.counted(self.query().filter(moved=True).filter_containing("command", part).filter_greater("created_at", earliest))

    def run_session_count(self) -> int:
        return len(self.grouped_counts(self.query().filter(moved=True), "session"))

    def has_total_request(self, reader: str, revision: float) -> bool:
        return self.counted(self.query().filter(watch_reader=reader, is_total_asked=True, reader_revision=revision)) > 0

    def total_request_candidates(self, session: str | None, latest_start: datetime) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, ended=False, is_total_asked=False).filter_unequal("watch_reader", "").filter_less("created_at", latest_start).order("id"))

    def running_watched(self) -> list[CommandOutput]:
        return self.selected_globally(self.query().filter(ended=False).filter_alternatives(self.query().filter(is_watched=True), self.query().filter_unequal("watch_reader", "")).order("id"))

    def all_carded(self) -> list[CommandOutput]:
        return self.selected_globally(self.query().filter_alternatives(self.query().filter(is_watched=True), self.query().filter(moved=True, ended=False)).order("id"))

    def carded_runs(self, session: str | None) -> list[CommandOutput]:
        return [output for output in self.selected(self.query().filter(session=session, ended=False).order("id")) if output.has_run_long(self.time_source.seconds())]

    def session_running(self, session: str) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, moved=True, ended=False).order("id"))

    def watched(self, session: str | None) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, is_watched=True).order("id"))

    def unread(self, session: str) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, moved=True, ended=True, is_announced=True, is_read=False, watch_reader="").order("id"))

    def recent_interruptions(self, cutoff_at: datetime) -> list[CommandOutput]:
        return self.selected(self.query().filter(is_interrupted=True, moved=True).filter_greater("updated_at", cutoff_at).order("id"))

    def unannounced(self, session: str) -> list[CommandOutput]:
        return self.selected(self.query().filter(session=session, moved=True, ended=True, is_announced=False).order("id"))

    def is_running(self, folder: Path) -> bool:
        if not folder.is_dir() or (folder / "done").is_file():
            return False
        return Heartbeat(folder).is_running(self.time_source.seconds(), folder.stat().st_mtime)

    def stored_folders(self) -> set[str]:
        return {output.folder for output in self.selected_globally(self.query())}

    def surplus(self, stored: int) -> list[CommandOutput]:
        return [output for output in reversed(self.selected_globally(self.query().order_descending("id").offset(stored))) if output.ended]

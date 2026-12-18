from journal.events.listener import Listener
from journal.events.rows.reader_report_judged import ReaderReportJudged
from journal.features.verification.support.verifier_dispatch import VerifierDispatch


class VerifierRetirement(Listener[ReaderReportJudged]):
    """A verifier's verdict marks it judged; its process is left to end its turn, so the reply to its verdict reaches it, and it is sent its next judgement only once that process has ended."""

    def __init__(self, dispatch: VerifierDispatch) -> None:
        self.dispatch = dispatch

    def handle(self, event: ReaderReportJudged) -> None:
        self.dispatch.retired(event.verifier_session, event.environment_id)

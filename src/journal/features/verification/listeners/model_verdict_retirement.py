from journal.events.listener import Listener
from journal.events.rows.worker_model_judged import WorkerModelJudged
from journal.features.verification.support.verifier_dispatch import VerifierDispatch


class ModelVerdictRetirement(Listener[WorkerModelJudged]):
    """A verifier's verdict on a worker's model marks it judged, as a verdict on a dismissal does."""

    def __init__(self, dispatch: VerifierDispatch) -> None:
        self.dispatch = dispatch

    def handle(self, event: WorkerModelJudged) -> None:
        self.dispatch.retired(event.verifier_session, event.environment_id)

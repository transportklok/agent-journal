from _thread import LockType
from threading import Lock
from typing import Callable

from journal.features.workers.support.allowed_models import AllowedModels
from journal.features.verification.support.verifier_runner import VerifierRunner
from journal.models.link import Link
from journal.models.scoped import Scoped
from journal.models.support.ref import Ref
from journal.models.verifier import Verifier
from journal.providers.providers import Providers
from journal.repositories.agents import Agents
from journal.repositories.links import Links
from journal.features.workers.workers_options import WorkersOptions
from journal.repositories.setting_rows import SettingRows
from journal.repositories.verifiers import Verifiers
from journal.support.actor import Actor
from journal.support.process_check import ProcessCheck
from journal.support.rejection import Rejection

VERIFIES = "verifies"
DIOGENES = "Diogenes, lamp-bearer of the honest reason"


class VerifierDispatch:
    """Sends a verifier, as the journal and never an agent, on the general model, Sonnet at the least, since a verdict on a job's model is a judgement: the idle one on that model that judged last and whose process has ended, in its own session with its memory of that judgement, else a new one named after Diogenes, handed the evidence as its whole brief, linked to the row whose dismissal it judges, and started by its own runner; and finds the row a verifier judges now, the last it was linked to. A dismissal taken back is dropped from the verifier's link."""

    def __init__(self, verifiers: Verifiers, links: Links, runner: VerifierRunner, providers: Providers, allowed: AllowedModels, settings: SettingRows, agents: Agents) -> None:
        self.verifiers, self.links, self.runner, self.providers, self.allowed, self.settings, self.agents = verifiers, links, runner, providers, allowed, settings, agents
        self.waiting: dict[int, list[tuple[Scoped, str, str | None, Callable[[], bool]]]] = {}
        self.waiting_locks: dict[int, LockType] = {}
        self.waiting_locks_lock = Lock()

    def sent(self, target: Scoped, brief: str, pending: Callable[[], bool]) -> Verifier | None:
        return self.dispatch_when_available(target, brief, pending)

    def dispatched_with(self, target: Scoped, brief: str, model: str, pending: Callable[[], bool]) -> Verifier | None:
        return self.dispatch_when_available(target, brief, pending, model)

    def dispatch_when_available(self, target: Scoped, brief: str, pending: Callable[[], bool], requested_model: str | None = None) -> Verifier | None:
        with self.waiting_lock(target.environment_id):
            queued = self.waiting.get(target.environment_id)
            if queued:
                queued.append((target, brief, requested_model, pending))
                return None
            provider = self.provider(target.environment_id)
            model = requested_model or self.general_model(provider)
            if len(self.verifiers.busy()) >= self.settings.integer(WorkersOptions.VERIFIER_LIMIT):
                self.waiting.setdefault(target.environment_id, []).append((target, brief, requested_model, pending))
                return None
            verifier = self.dispatch(target, brief, model, provider)
            if verifier is None:
                self.waiting.setdefault(target.environment_id, []).append((target, brief, requested_model, pending))
            return verifier

    def dispatch(self, target: Scoped, brief: str, model: str, provider: str) -> Verifier | None:
        if len(self.verifiers.busy()) >= self.settings.integer(WorkersOptions.VERIFIER_LIMIT):
            return None
        idle = self.verifiers.idle(provider, model)
        if idle:
            return self.judging(idle[0].next_judgement(brief), target, idle[0].session)
        return self.judging(Verifier(environment_id=target.environment_id, name=DIOGENES, brief=brief, provider=provider, model=model), target, "")

    def retired(self, session: str, environment_id: int) -> None:
        """Marks the verifier of a session judged, leaves its process to end its turn, and releases the next judgement."""
        for verifier in self.verifiers.session_checkers(session):
            judged = verifier.judged()
            self.verifiers.save(judged if ProcessCheck.is_running(judged.pid) else judged.exited(), Actor.system())
        self.released(environment_id)

    def released(self, environment_id: int) -> None:
        with self.waiting_lock(environment_id):
            queue = self.waiting.get(environment_id, [])
            while queue:
                target, brief, model, pending = queue[0]
                if not pending():
                    queue.pop(0)
                    continue
                provider = self.provider(environment_id)
                selected_model = model or self.general_model(provider)
                if self.dispatch(target, brief, selected_model, provider) is None:
                    return
                queue.pop(0)
            self.waiting.pop(environment_id, None)

    def waiting_lock(self, environment_id: int) -> Lock:
        with self.waiting_locks_lock:
            return self.waiting_locks.setdefault(environment_id, Lock())

    def general_model(self, provider: str | None = None) -> str:
        return self.allowed.strongest(provider or self.providers.default().name, "verifier")

    def provider(self, environment_id: int) -> str:
        return self.agents.orchestrator_provider(environment_id) or self.providers.default().name

    def judging(self, verifier: Verifier, target: Scoped, resume: str) -> Verifier:
        verifier = self.verifiers.save(verifier, Actor.system())
        self.links.save(Link(source=Ref.build(verifier), target=Ref.build(target), link_type=VERIFIES), Actor.system())
        return self.runner.start(verifier, resume)

    def judged(self, number: int) -> Ref:
        targets = self.links.targets(self.verifiers.find(number), VERIFIES)
        if not targets:
            raise Rejection(f"verifier {number} judges nothing: only a verifier the journal sent gives a verdict")
        return targets[-1]

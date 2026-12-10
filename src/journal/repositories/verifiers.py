from journal.models.verifier import Verifier
from journal.models.verifier_state import VerifierState
from journal.repositories.checkers import Checkers


class Verifiers(Checkers[Verifier]):
    model = Verifier

    def working(self) -> list[Verifier]:
        return self.selected(self.query().filter_listed("state", [VerifierState.VERIFYING, VerifierState.JUDGED]).order("id"))

    def idle(self, provider: str | None = None, model: str | None = None) -> list[Verifier]:
        query = self.query().filter(state=VerifierState.JUDGED, pid=0)
        if provider is not None:
            query = query.filter(provider=provider)
        if model is not None:
            query = query.filter(model=model)
        return self.newest(query.limit(1))

    def busy(self) -> list[Verifier]:
        query = self.query().filter_alternatives(
            self.query().filter(state=VerifierState.VERIFYING),
            self.query().filter(state=VerifierState.JUDGED).filter_greater("pid", 0),
        )
        return self.selected(query.order("id"))

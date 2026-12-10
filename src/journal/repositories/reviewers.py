from journal.models.reviewer import Reviewer
from journal.models.reviewer_state import ReviewerState
from journal.repositories.checkers import Checkers


class Reviewers(Checkers[Reviewer]):
    model = Reviewer

    def idle(self, provider: str | None = None) -> list[Reviewer]:
        query = self.query().filter(state=ReviewerState.REVIEWED)
        if provider is not None:
            query = query.filter(provider=provider)
        return self.selected(query.order("id"))

    def active(self, provider: str | None = None) -> list[Reviewer]:
        query = self.query().filter_listed("state", [ReviewerState.REVIEWING, ReviewerState.REVIEWED])
        if provider is not None:
            query = query.filter(provider=provider)
        return self.selected(query.order("id"))

    def busy(self) -> list[Reviewer]:
        return self.selected(self.query().filter(state=ReviewerState.REVIEWING).order("id"))

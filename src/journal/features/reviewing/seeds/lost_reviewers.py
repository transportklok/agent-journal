from journal.features.reviewing.support.reviewer_runner import ReviewerRunner
from journal.features.seed import Seed
from journal.repositories.environments import Environments
from journal.repositories.reviewers import Reviewers
from journal.repositories.scope import Scope
from journal.support.process_check import ProcessCheck


class LostReviewers(Seed):
    """At boot a reviewer still reviewing whose process is gone, as the stop of the server leaves it, is ended, which hands its
    work back: on the hosted journal a restart killed reviewer 4892 during its review and worker 5021 showed a review pending
    for good (2 Dec)."""

    def __init__(self, environments: Environments, scope: Scope, reviewers: Reviewers, runner: ReviewerRunner) -> None:
        self.environments, self.scope, self.reviewers, self.runner = environments, scope, reviewers, runner

    def run(self) -> None:
        for environment in self.environments.rows():
            with self.scope.environment(environment.row_id):
                for reviewer in self.reviewers.active():
                    if reviewer.is_reviewing() and not ProcessCheck.is_running(reviewer.pid):
                        self.runner.ended(reviewer)

from journal.config import Config
from journal.engine.job import Job
from journal.features.workers.support.carry_refusals import CarryRefusals
from journal.repositories.environments import Environments
from journal.repositories.scope import Scope
from journal.support.inner_repositories import InnerRepositories

MAIN = "main"


class CarryRefresh(Job):
    """Every ten minutes, brings the carry refs of the project's checkout and its inner repositories up to origin, whether or not a worker rebases, and hands a refused take-in to the main environment's chat."""

    interval_seconds = 600.0

    def __init__(self, config: Config, refusals: CarryRefusals, environments: Environments, scope: Scope) -> None:
        self.config, self.refusals, self.environments, self.scope = config, refusals, environments, scope

    def tick(self, time: float) -> None:
        main = self.environments.name_row(MAIN)
        if main is None:
            return
        with self.scope.environment(main.row_id):
            for checkout in (self.config.root, *(self.config.root / name for name in InnerRepositories(self.config.root).names())):
                self.refusals.refreshed(checkout, main.row_id, None)

from journal.engine.job import Job
from journal.hooks.support.researcher_hooks import ResearcherHooks
from journal.repositories.agents import Agents
from journal.repositories.scope import Scope
from journal.support.agent_role import AgentRole
from journal.support.missing_row import MissingRow

# a subagent that has not been heard from for this long lost its end (its session died with a journal or container restart)
STALE_HOURS = 6


class StaleResearcherClose(Job):
    """Every quarter hour a subagent whose row has not moved for six hours is ended as its end hook would have ended it, so rows
    whose end was lost to a restart do not stay unended for ever. On 10 Dec 364 such rows, some from October, were read and
    built on every request that lists the unended agents, about 200 ms each time, and the journal's pages took seconds.
    A row ended this way comes back by itself if its subagent is heard from again."""

    interval_seconds = 900.0

    def __init__(self, agents: Agents, researchers: ResearcherHooks, scope: Scope) -> None:
        self.agents, self.researchers, self.scope = agents, researchers, scope

    def tick(self, time: float) -> None:
        for agent in self.agents.unended():
            if agent.role == AgentRole.SUBAGENT and time - agent.update_time.timestamp() > STALE_HOURS * 3600:
                with self.scope.environment(agent.environment_id):
                    self.closed(agent)

    def closed(self, agent) -> None:
        """One row whose end cannot be told to a listener (its dispatcher's row gone, as on 10 Dec) does not stop the others."""
        try:
            self.researchers.closed(agent)
        except MissingRow:
            pass

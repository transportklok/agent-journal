from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.main.orchestrator_two_phase_plan import OrchestratorTwoPhasePlan
from tests.stories.fixtures.state_fixture import StateFixture

# the sentence the plan's brief names the branch its work is on with, as a worker's branch is cut from it
PLAN_BASE = "Repositories: platform, mytimeflow, on feature/payroll-framework-v2."


class OrchestratorPlanNamingItsBranch(StateFixture):
    """The orchestrator's approved two-phase plan, whose brief names the branch its work is on: story.plans.first, story.tasks.first_phase and story.tasks.second_phase."""

    stack = (Orchestrating,)

    parent = OrchestratorTwoPhasePlan

    def steps(self, story) -> None:
        story.agent_runs(story.agents.main, f"plan brief {self.plans.first} 'Payroll for every country. {PLAN_BASE}'")

    def expected(self, story) -> None:
        story.expect_plan(self.plans.first, brief=f"Payroll for every country. {PLAN_BASE}")
        story.expect_stack(story.agents.main, Orchestrating)

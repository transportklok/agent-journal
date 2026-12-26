from journal.engine.conduct import Conduct
from journal.engine.support.settings import Settings
from journal.engine.support.transition import Transition
from journal.events.agent.agent_event import AgentEvent
from journal.events.agent.tool_finished import ToolFinished
from journal.features.memory.memory_conduct import threshold_check
from journal.features.memory.memory_nudges import MemoryNudges
from journal.features.memory.memory_part import MemoryPart

ARRIVAL_NOUN = "clock-in"


class WorkerMemoryConduct(Conduct):
    """The memory feature's conduct toward a worker: every rule by its number and first sentence, then its own memories by weight, once its journal clock-in has run, on its first job or a next one sent to it, and WeighingMemories pushed over its work at a mark of its own context window."""

    def on_agent_event(self, event: AgentEvent, settings: Settings) -> Transition:
        return threshold_check(self, event, settings)

    def on_tool_finished(self, event: ToolFinished, settings: Settings) -> Transition:
        if event.subagent or not event.call.is_journal_noun(ARRIVAL_NOUN):
            return self.none()
        memory = event.data.part(MemoryPart)
        rules = (MemoryNudges.WORKER_RULES.create(rules=memory.rules),) if memory.rules else ()
        shown = (MemoryNudges.WORKER_MEMORIES.create(memories="; ".join(memory.shown)),) if memory.shown else ()
        return self.none(*rules, *shown)

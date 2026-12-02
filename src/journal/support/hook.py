from dataclasses import dataclass, field, replace

from journal.support.hook_type import HookType
from journal.support.actor import Actor
from journal.support.researcher_session import ResearcherSession

RESEARCHER_KINDS = (HookType.PRE_TOOL_USE, HookType.POST_TOOL_USE, HookType.POST_TOOL_USE_FAILURE)
SUBAGENT_KEYS = ("agent_id", "subagent_id")


@dataclass(frozen=True)
class Hook:
    """What the agent's hook script posts, as the agent sent it, with the id of the launch it was loaded from, the millisecond the script started at when it stamped its request, measured from the journal's boot when it waited for one, and the seconds it waited, the id the script gave this firing, the same when it sends it again, and, for a worker's hook its journal did not answer at first, when that silence started; when stored, a tool's response is cut to KEPT characters a text, so a long read or a command's whole output is not stored again for every call."""

    RESPONSE_CHARACTERS = 4000

    hook_type: HookType
    session: str
    environment: str
    provider: str = "claude"
    body: dict = field(default_factory=dict)
    started_ms: int = 0
    launch: str = ""
    worker: int | None = None
    verifier: int | None = None
    reviewer: int | None = None
    actor_token: str | None = None
    boot_wait_seconds: float = 0.0
    firing: str = ""
    silence_start: str = ""
    researcher: bool = False

    @classmethod
    def parse(cls, body: dict, environment: str, provider: str, launch: str) -> "Hook":
        return cls(HookType(body["hook_event_name"]), body["session_id"], environment, provider, body, launch=launch)

    def worker_hook(self, number: int, token: str | None) -> "Hook":
        return replace(self, worker=number, actor_token=token)

    def verifier_hook(self, number: int, token: str | None) -> "Hook":
        return replace(self, verifier=number, actor_token=token)

    def reviewer_hook(self, number: int, token: str | None) -> "Hook":
        return replace(self, reviewer=number, actor_token=token)

    def actor(self) -> Actor:
        if self.worker is not None:
            return Actor.worker(self.worker)
        if self.verifier is not None:
            return Actor.verifier(self.verifier)
        if self.reviewer is not None:
            return Actor.reviewer(self.reviewer)
        return Actor.agent(self.session)

    def is_sent(self) -> bool:
        return self.worker is not None or self.verifier is not None or self.reviewer is not None

    def is_researcher(self) -> bool:
        return bool(self.subagent) and self.hook_type in RESEARCHER_KINDS

    @property
    def researcher_session(self) -> str:
        return ResearcherSession.joined(self.session, self.subagent)

    def researcher_hook(self) -> "Hook":
        body = {key: value for key, value in self.body.items() if key not in SUBAGENT_KEYS}
        return replace(self, session=self.researcher_session, body={**body, "session_id": self.researcher_session}, researcher=True)

    def stamped(self, started_ms: int) -> "Hook":
        return replace(self, started_ms=started_ms)

    def boot_delayed(self, seconds: float) -> "Hook":
        return replace(self, boot_wait_seconds=seconds)

    def fired(self, firing: str) -> "Hook":
        return replace(self, firing=firing)

    def silenced(self, start: str) -> "Hook":
        return replace(self, silence_start=start)

    def key(self) -> str:
        return f"hook:{self.session}:{self.hook_type.value}:{self.firing}" if self.firing else ""

    def stored(self) -> dict:
        if "tool_response" not in self.body:
            return self.body
        return {**self.body, "tool_response": self.cut(self.body["tool_response"])}

    @classmethod
    def cut(cls, value):
        if isinstance(value, str):
            return value[: cls.RESPONSE_CHARACTERS]
        if isinstance(value, dict):
            return {key: cls.cut(inner) for key, inner in value.items()}
        if isinstance(value, list):
            return [cls.cut(inner) for inner in value]
        return value

    @property
    def tool(self) -> str:
        return self.body.get("tool_name", "")

    @property
    def input(self) -> dict:
        return self.body.get("tool_input", {})

    @property
    def transcript_path(self) -> str:
        return str(self.body.get("transcript_path", ""))

    @property
    def output(self) -> str:
        return self.output_text(self.body.get("tool_response", ""))

    @property
    def error(self) -> str:
        return str(self.body.get("error", ""))

    @property
    def response(self) -> dict:
        response = self.body.get("tool_response", "")
        return response if isinstance(response, dict) else {}

    @staticmethod
    def output_text(response) -> str:
        if isinstance(response, dict):
            return "\n".join(part for part in (response.get("stdout", ""), response.get("stderr", "")) if part) or str({k: v for k, v in response.items() if k not in ("stdout", "stderr")})
        return response if isinstance(response, str) else str(response)

    @property
    def text(self) -> str:
        return self.body.get("prompt", "") or self.body.get("delta", "") or self.body.get("message", "")

    @property
    def turn_id(self) -> str:
        return self.body.get("message_id", "") or self.body.get("turn_id", "")

    @property
    def index(self) -> int:
        return int(self.body.get("index", 0))

    @property
    def final(self) -> bool:
        return bool(self.body.get("final", True))

    @property
    def source(self) -> str:
        return self.body.get("source", "")

    @property
    def folder(self) -> str:
        return str(self.body.get("cwd", ""))

    @property
    def stop_refused_earlier(self) -> bool:
        return bool(self.body.get("stop_hook_active"))

    @property
    def subagent(self) -> str:
        return next((str(self.body[key]) for key in SUBAGENT_KEYS if self.body.get(key)), "")

    @property
    def subagent_report(self) -> str:
        return self.assistant_message

    @property
    def assistant_message(self) -> str:
        return self.body.get("last_assistant_message", "")

    def is_pre_tool_use(self) -> bool:
        return self.hook_type == HookType.PRE_TOOL_USE

    def is_session_end(self) -> bool:
        return self.hook_type == HookType.SESSION_END

    def is_session_start(self) -> bool:
        return self.hook_type == HookType.SESSION_START

    def is_main_agent_hook(self) -> bool:
        return not self.researcher and self.worker is None and not self.is_sent()

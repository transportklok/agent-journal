import contextvars
import queue
import threading
from dataclasses import replace
from typing import Iterator

from journal.features.aliases.support.worker_alias_line import WorkerAliasLine
from journal.models.alias import Alias
from journal.features.registry import Registry
from journal.features.aliases.support.plain_alias_line import PlainAliasLine
from journal.console.console import Console
from journal.features.aliases.support.alias_lines import AliasLines
from journal.support.caller import Caller
from journal.support.caller_variables import CallerVariables
from journal.hooks.support.agent_identity import REFUSAL as IDENTITY_REFUSAL, AgentIdentity
from journal.providers.providers import Providers
from journal.support.plugin_tokens import PluginTokens
from journal.http.support.subagent_commands import SubagentCommands
from journal.console.support.outcome import Outcome
from journal.http.support.cli_post import CliPost
from journal.http.support.request import Request
from journal.http.support.stream_response import StreamResponse
from journal.features.shell.support.shell_runner import EXIT
from journal.support.response import Response
from journal.engine.support.launch_files import LaunchFiles
from journal.features.shell.support.background_commands import BackgroundCommands

ACTOR_HEADER = "x-journal-actor"
THREAD_HEADER = "x-journal-thread"
EXEC = "__journal_exec"


class CliController:
    """The shim posts an argv here; the server runs it on the console it already has loaded and answers with the outcome, or with the line an alias stands for, which the shim runs itself. A command from a shell whose launch id is not its environment's is not accepted as the running agent's. A background command's printed lines go out as they are printed, into the output its shell line writes, with its errors and exit line once it ends."""

    def __init__(self, console: Console, tokens: PluginTokens, subagents: SubagentCommands, launches: LaunchFiles, providers: Providers, aliases: AliasLines, identity: AgentIdentity, background: BackgroundCommands, worker_lines: WorkerAliasLine, plain_lines: PlainAliasLine, registry: Registry) -> None:
        self.background, self.registry = background, registry
        self.alias_lines = {WorkerAliasLine: worker_lines, PlainAliasLine: plain_lines}
        self.console, self.tokens, self.subagents, self.launches, self.providers, self.aliases = console, tokens, subagents, launches, providers, aliases
        self.identity = identity

    def run(self, request: Request) -> Response:
        variables = CallerVariables.parsed(request.body, self.providers.default().name)
        if not self.is_known(variables):
            return Response.json(self.token_refusal(variables), 403)
        return Response.json(self.outcome(variables, request.body["argv"], request))

    def run_posted(self, request: Request) -> StreamResponse:
        posted = CliPost.parsed(request.body["raw"])
        variables = replace(self.providers.caller_variables(posted.environment), environment=request.environment)
        alias = self.aliases.called(posted.argv)
        if alias is not None and self.is_known(variables):
            return self.alias_answer(alias, posted.argv, self.caller(variables, posted.argv, request))
        if self.is_known(variables) and self.background.is_background_command(posted.argv):
            return StreamResponse("text/plain", self.streamed(variables, posted.argv, request))
        outcome = self.outcome(variables, posted.argv, request) if self.is_known(variables) else self.token_refusal(variables)
        return StreamResponse("text/plain", iter([self.ending(outcome.text + outcome.error, outcome.code)]))

    @staticmethod
    def ending(text: str, code: int) -> bytes:
        return f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}{EXIT} {code}\n".encode()

    def streamed(self, variables: CallerVariables, argv: list[str], request: Request) -> Iterator[bytes]:
        lines: queue.Queue = queue.Queue()
        outcomes: list[Outcome] = []
        faults: list[Exception] = []
        caller, context = self.caller(variables, argv, request), contextvars.copy_context()
        threading.Thread(target=context.run, args=(self.performed, argv, caller, lines, outcomes, faults), name="cli-stream", daemon=True).start()
        streamed_text = ""
        while (text := lines.get()) is not None:
            streamed_text += text
            yield text.encode()
        if faults:
            raise faults[0]
        outcome = outcomes[0]
        remainder = outcome.text[len(streamed_text):] + outcome.error
        yield self.ending(remainder or ("\n" if streamed_text and not streamed_text.endswith("\n") else ""), outcome.code)

    def performed(self, argv: list[str], caller: Caller, lines: queue.Queue, outcomes: list[Outcome], faults: list[Exception]) -> None:
        """Run the command on its own thread; a fault it raises goes back to the request's thread, which raises it there."""
        try:
            outcomes.append(self.console.run_streamed(argv, caller, lines))
        except Exception as fault:
            faults.append(fault)
        finally:
            lines.put(None)

    def alias_answer(self, alias: Alias, argv: list[str], caller: Caller) -> StreamResponse:
        if self.is_alias_refused(alias, caller):
            return StreamResponse("text/plain", iter([f"a {caller.role.value} may not run the alias journal {argv[0]}: an alias is the main agent's own shell line\n{EXIT} 1\n".encode()]))
        return StreamResponse("text/plain", iter([f"{EXEC} {alias.terminal_line(self.alias_lines[self.registry.role_file(caller.role).alias_line()].argv(argv, caller)[1:])}\n{EXIT} 0\n".encode()]))

    def is_alias_refused(self, alias: Alias, caller: Caller) -> bool:
        return not self.registry.role_file(caller.role).runs_alias(alias)

    def is_known(self, variables: CallerVariables) -> bool:
        plugin_proof = variables.plugin is None or self.tokens.matches(variables.plugin, variables.token)
        return plugin_proof and self.identity.is_proven(variables)

    def token_refusal(self, variables: CallerVariables) -> Outcome:
        if variables.plugin is not None and not self.tokens.matches(variables.plugin, variables.token):
            return Outcome.refused(f"the journal does not know this token for plugin {variables.plugin}\n")
        return Outcome.refused(IDENTITY_REFUSAL)

    def outcome(self, variables: CallerVariables, argv: list[str], request: Request) -> Outcome:
        return self.console.run(argv, self.caller(variables, argv, request))

    def caller(self, variables: CallerVariables, argv: list[str], request: Request) -> Caller:
        caller = (variables if self.launches.is_launch(variables.environment, variables.launch) else replace(variables, agent_shell=False)).caller()
        subagent = self.subagents.subagent_session(caller, argv, request.headers.get(ACTOR_HEADER), request.headers.get(THREAD_HEADER))
        return caller if subagent is None else caller.subagent_caller(subagent)

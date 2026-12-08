import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from journal.config import Config
from journal.support.output_mask import OutputMask
from journal.features.secrets.support.client_variables import ClientVariables
from journal.features.secrets.support.github_token import GithubToken
from journal.features.secrets.support.programs import Programs
from journal.models.secret import Secret
from journal.support.secret_field import SecretField
from journal.support.rejection import Rejection
from journal.repositories.mcp_servers import McpServers
from journal.support.secret_values import SecretValues

PLACEHOLDER = re.compile(r"\{(\w+)\}")
TEMPORARY_HOME_VARIABLES = ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "GH_CONFIG_DIR", "DOCKER_CONFIG")
LONGEST_SECONDS = 7200


class SecretRun:
    """A secret given to one program it allows, in the journal's own process: the program found on a search path that excludes the project, run with a throwaway home and nothing of the agent's shell, given the value on its input or in variables, and its output returned with every form of the value masked."""

    def __init__(self, config: Config, values: SecretValues, servers: McpServers) -> None:
        self.config, self.values, self.servers = config, values, servers

    def run(self, secret: Secret, command: list[str], template: str, as_variables: bool) -> tuple[int, bytes]:
        program = self.program(secret, command)
        fields = [SecretField.build(raw) for raw in secret.fields]
        keys = self.servers.key_variables()
        if any(f.variable in keys for f in fields):
            raise Rejection(f"{secret.title} is the key of an MCP server, which only the journal itself uses: no program receives it")
        values = self.values.values()
        missing = [f.name for f in fields if f.variable not in values]
        if missing:
            raise Rejection(f"secret {secret.id} has no value for {', '.join(missing)} here: ask with `journal secret request`")
        name_index = {f.name: values[f.variable] for f in fields}
        self.check_template(secret, template, name_index)
        value = PLACEHOLDER.sub(lambda rows: name_index.get(rows[1], rows[0]), template) if template else next((values[f.variable] for f in fields if f.hidden), "")
        client = ClientVariables(command[0], {**self.plain_values(fields, values), **{f.name.lower(): values[f.variable] for f in fields}})
        tokens = self.program_variables(command[0])
        given = {**tokens, **(client.environment() if client.applies() else {})}
        mask = OutputMask({**{token: name for name, token in tokens.items()}, **{values[f.variable]: f.variable for f in fields if f.hidden}})
        runs = self.values.path.parent / "runs"
        runs.mkdir(mode=0o700, exist_ok=True)
        home = tempfile.mkdtemp(prefix="run-", dir=runs)
        try:
            defaults = client.defaults_file() if client.applies() else None
            if defaults:
                Path(home, ".my.cnf").write_text(defaults)
                Path(home, ".my.cnf").chmod(0o600)
            environ = {"PATH": self.search_path(), "LANG": os.environ.get("LANG", "C.UTF-8"), **dict.fromkeys(TEMPORARY_HOME_VARIABLES, home), **given, **({f.variable: values[f.variable] for f in fields} if as_variables else {})}
            finished = subprocess.run([program, *command[1:]], input=f"{value}\n".encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environ, cwd=self.config.root, timeout=LONGEST_SECONDS)
            return finished.returncode, mask.masked(finished.stdout)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    @staticmethod
    def check_template(secret: Secret, template: str, name_index: dict[str, str]) -> None:
        if "[secret " in template:
            raise Rejection(f"the --stdin template holds a masked value, {template!r}: write each value as {{field}}, one of {', '.join(name_index)}")
        unknown = [name for name in PLACEHOLDER.findall(template) if name not in name_index]
        if unknown:
            raise Rejection(f"secret {secret.id} has no field {', '.join(unknown)}: write each value as {{field}}, one of {', '.join(name_index)}")

    def plain_values(self, fields: list[SecretField], values: dict[str, str]) -> dict[str, str]:
        """The shown values stored beside a login's fields under its variable stem, such as HOST, PORT and DATABASE, by lower-case name."""
        stems = {f.variable.rsplit("_", 1)[0] + "_" for f in fields if "_" in f.variable}
        return {variable.removeprefix(stem).lower(): values[variable] for variable in self.values.shown() for stem in stems if variable.startswith(stem) and variable in values}

    def program_variables(self, name: str) -> dict[str, str]:
        if name != "gh":
            return {}
        token = GithubToken(self.config.root).found()
        if token is None:
            raise Rejection("gh needs GITHUB_TOKEN in the project root's .env or the journal's environment: a cached gh login is never used")
        return {"GITHUB_TOKEN": token}

    def program(self, secret: Secret, command: list[str]) -> str:
        if not command:
            raise Rejection("name the program after --, such as `journal secret run github -- gh api user`")
        name = command[0]
        if "/" in name:
            raise Rejection(f"name the program bare, as {Path(name).name}: a path could be a file of anyone's making")
        if Programs.is_withheld(name):
            raise Rejection(f"a secret is never passed to {name}: name the program that uses it directly, such as curl or gh")
        if name not in secret.programs:
            raise Rejection(f"secret {secret.id} may not go to {name}: `journal secret propose {secret.id} {name}`")
        rows = shutil.which(name, path=self.search_path())
        if rows is None:
            raise Rejection(f"no program {name} on this machine")
        return rows

    def search_path(self) -> str:
        root = self.config.root.resolve()
        stored = [p for p in os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep) if p and not Path(p).resolve().is_relative_to(root)]
        return os.pathsep.join(stored)

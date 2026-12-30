import json
import os
from pathlib import Path

import pytest

from journal.features.mcp import keyed_start
from journal.features.mcp.support.mcp_catalogue import McpCatalogue
from journal.features.mcp.support.provider_config import KEYED_START
from journal.launcher.launch import Launch
from journal.support.choice import Choice
from journal.models.mcp_server import McpServer
from journal.providers.support.mcp_tables import McpTables
from journal.support.private_folder import PrivateFolder

STARTER = ("/usr/bin/python3", "-I", str(KEYED_START), "/home/keys.json")
SENTRY = McpServer(name="sentry-selfhosted", command="env", args=("SENTRY_HOST=sentry.transportklok.nl", "npx", "-y", "@sentry/mcp-server@4.9.0"), key_var="SENTRY_AUTH_TOKEN", auth="key")


class Exec(Exception):
    """What the starter would have run, caught in place of replacing the test's process."""


def run_starter(monkeypatch, keys: Path, name: str) -> tuple[str, list[str], dict]:
    def caught(program, argv, env):
        raise Exec(program, argv, env)
    monkeypatch.setattr(os, "execvpe", caught)
    with pytest.raises(Exec) as ran:
        keyed_start.started([str(keys), name, "SENTRY_AUTH_TOKEN", "npx", "-y", "@sentry/mcp-server@4.9.0"])
    return ran.value.args


def test_each_keyed_server_process_gets_its_own_key_under_a_shared_variable_and_nothing_else_does(tmp_path: Path, monkeypatch):
    keys = tmp_path / "keys.json"
    keys.write_text(json.dumps({"sentry-selfhosted": "test-key-one", "sentry-second": "test-key-two"}))
    monkeypatch.delenv("SENTRY_AUTH_TOKEN", raising=False)
    program, argv, env = run_starter(monkeypatch, keys, "sentry-selfhosted")
    assert program == "npx" and env["SENTRY_AUTH_TOKEN"] == "test-key-one" and "test-key-two" not in env.values()
    assert all("test-key" not in arg for arg in argv), "the key is in no command line"
    assert run_starter(monkeypatch, keys, "sentry-second")[2]["SENTRY_AUTH_TOKEN"] == "test-key-two", "a second server with the same variable keeps its own value"
    assert "SENTRY_AUTH_TOKEN" not in os.environ, "the starter's own caller never holds the key"


def test_a_keyed_server_without_its_key_does_not_start(tmp_path: Path, capsys):
    assert keyed_start.started([str(tmp_path / "keys.json"), "sentry-selfhosted", "SENTRY_AUTH_TOKEN", "npx"]) == 1
    assert "key field on the journal's MCP page" in capsys.readouterr().err


def test_a_keyed_server_is_written_for_every_program_through_the_starter_with_no_key_and_no_key_reference():
    started = SENTRY.started_through(STARTER)
    assert started.shape() == {"command": "/usr/bin/python3", "args": ["-I", str(KEYED_START), "/home/keys.json", "sentry-selfhosted", "SENTRY_AUTH_TOKEN", "env", "SENTRY_HOST=sentry.transportklok.nl", "npx", "-y", "@sentry/mcp-server@4.9.0"]}
    table = McpTables.table(started)
    assert "env =" not in table and "${" not in table and "bearer_token_env_var" not in table
    plain = McpServer(name="playwright", command="npx", args=("-y", "@playwright/mcp@latest"))
    assert plain.started_through(STARTER) == plain, "a server with no key starts as it is"


def test_the_self_hosted_sentry_is_offered_pinned_with_inspect_and_triage_beside_the_hosted_one():
    server = McpCatalogue().lookup("sentry-selfhosted").server()
    assert server.state == "needs_key" and server.key_var == "SENTRY_AUTH_TOKEN" and server.auth == "key"
    assert server.args == ("SENTRY_HOST=sentry.transportklok.nl", "npx", "-y", "-p", "node@22", "-p", "@sentry/mcp-server@4.9.0", "sentry-mcp", "mcp", "--skills=inspect,triage"), "the server needs Node 22.15 or newer, which npx brings beside an older one"
    assert McpCatalogue().lookup("sentry").url == "https://mcp.sentry.dev/mcp", "the hosted Sentry stays as it was"


def test_chatwoot_is_offered_pinned_to_our_instance_with_its_key_in_the_protected_field():
    server = McpCatalogue().lookup("chatwoot").server()
    assert server.state == "needs_key" and server.key_var == "CHATWOOT_API_TOKEN" and server.auth == "key"
    assert server.args == ("CHATWOOT_BASE_URL=https://chat.transportklok.nl", "npx", "-y", "@gibahjoe/chatwoot-mcp-server@1.3.0")


def test_an_agent_is_launched_without_any_mcp_servers_key(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    keys = PrivateFolder(tmp_path).keys_file()
    keys.parent.mkdir(parents=True)
    keys.write_text(json.dumps({"sentry-selfhosted": "test-key-one"}))
    environ = Launch.parse(["claude"], tmp_path).environ(Choice("spike", "", True), "launch-1")
    assert "test-key-one" not in environ.values(), "no agent shell, worker or other server inherits a key"


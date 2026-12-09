from journal.features.profiles.support.profile_files import ProfileFiles
from journal.providers.support.profile_type import ProfileType

PROFILES = {profile.name: profile for profile in ProfileFiles.PROFILES}
READ_ONLY = ("journal-researcher", "journal-debugger", "journal-planner", "journal-plan-reviewer")
WORKERS = ("journal-senior", "journal-medior")


def tools(name: str) -> list[str]:
    return [tool.strip() for tool in PROFILES[name].tools.split(",")]


def test_every_read_only_subagent_gets_tool_search_and_the_read_tools_of_the_connectors():
    for name in READ_ONLY:
        assert "ToolSearch" in tools(name)
        assert "mcp__claude_ai_Gmail__search_threads" in tools(name)
        assert "mcp__claude_ai_Slack__slack_read_thread" in tools(name)
        assert "mcp__claude_ai_Pipedrive__getPerson" in tools(name)


def test_no_read_only_subagent_gets_a_connector_tool_that_sends_or_changes():
    for name in READ_ONLY:
        connector_tools = [tool for tool in tools(name) if tool.startswith("mcp__")]
        assert not [tool for tool in connector_tools if tool.endswith("*")]
        assert not [tool for tool in connector_tools if any(word in tool.lower() for word in ("send", "reply", "forward", "create", "update", "delete", "trash", "add", "write"))]


def test_every_worker_gets_tool_search_and_every_tool_of_each_connector():
    for name in WORKERS:
        assert PROFILES[name].profile_type == ProfileType.WORKER
        assert "ToolSearch" in tools(name)
        assert {"mcp__claude_ai_Gmail__*", "mcp__claude_ai_Slack__*", "mcp__claude_ai_Sentry__*", "mcp__claude_ai_TransportKlok__*"} <= set(tools(name))

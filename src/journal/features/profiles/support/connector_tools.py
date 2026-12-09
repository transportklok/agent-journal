CONNECTOR_PREFIX = "mcp__claude_ai_"
SEARCH = "ToolSearch"

CONNECTOR_READS = {
    "Gmail": ("search_threads", "get_thread", "get_message", "list_labels", "list_drafts", "get_draft", "download_gmail_attachment"),
    "Slack": ("slack_read_canvas", "slack_read_channel", "slack_read_file", "slack_read_list", "slack_read_list_comments", "slack_read_thread",
              "slack_read_user_profile", "slack_search_channels", "slack_search_emojis", "slack_search_public", "slack_search_public_and_private",
              "slack_search_users", "slack_get_reactions", "slack_list_channel_members", "slack_list_user_channels"),
    "Pipedrive": ("getAccountContext", "getActivities", "getActivity", "getDeal", "getDealMailMessages", "getDealProductField", "getDealProductFields",
                  "getDealProducts", "getDeals", "getDealsProducts", "getLead", "getLeadConversionStatus", "getLeads", "getMailMessage", "getMailThread",
                  "getMailThreadMessages", "getMailThreads", "getNote", "getNotes", "getOrganization", "getOrganizationMailMessages", "getOrganizations",
                  "getPerson", "getPersonMailMessages", "getPersonProducts", "getPersons", "getProduct", "getProductDeals", "getProductFiles",
                  "getProductImage", "getProductVariations", "getProducts", "getProject", "getProjectActivities", "getProjectChangelog",
                  "getProjectGroups", "getProjectPlan", "getProjectTasks", "getProjects", "getProjectsBoard", "getProjectsBoards", "getProjectsPhase",
                  "getProjectsPhases", "getStage", "getStages", "searchDeals", "searchLeads", "searchOrganization", "searchPersons", "searchProducts",
                  "searchProjects"),
    "Fireflies": ("fireflies_fetch", "fireflies_search", "fireflies_get_active_meetings", "fireflies_get_analytics", "fireflies_get_channel",
                  "fireflies_get_rule_executions", "fireflies_get_soundbites", "fireflies_get_summary", "fireflies_get_transcript",
                  "fireflies_get_transcript_parts", "fireflies_get_transcripts", "fireflies_get_user", "fireflies_get_user_contacts",
                  "fireflies_get_usergroups", "fireflies_list_channels"),
    "Google_Drive": ("search_files", "read_file_content", "download_file_content", "get_file_metadata", "get_file_permissions",
                     "get_shared_drive_metadata", "list_file_revisions", "list_recent_files", "list_shared_drives"),
    "Google_Docs": ("read_doc",),
    "Google_Calendar": ("list_calendars", "list_events", "get_event", "search_events", "suggest_time"),
    "TransportKlok": ("get_authenticated_user", "get_organization_context", "list_organizations", "list_actions", "describe_action", "read_page"),
    "Wispr_Flow": ("get_calendar_event", "get_meeting", "get_meeting_by_calendar_id", "get_meeting_participants_enriched", "get_participant_contacts",
                   "get_scratchpad_note", "get_upcoming_meeting", "list_folder_meetings", "list_folders", "list_meeting_series", "list_series_rules",
                   "list_upcoming_meetings", "resolve_calendar_link", "resolve_share_link", "search_calendar_events", "search_meetings",
                   "search_scratchpad_notes"),
    "Claude_Docs": ("guide", "query", "read"),
}
CONNECTORS = (*CONNECTOR_READS, "Sentry")


def with_connector_reads(tools: str) -> str:
    """The tools plus ToolSearch and every read-only tool of each claude.ai connector."""
    return ", ".join((tools, SEARCH, *(f"{CONNECTOR_PREFIX}{server}__{tool}" for server, reads in CONNECTOR_READS.items() for tool in reads)))


def with_every_connector_tool(tools: str) -> str:
    """The tools plus ToolSearch and every tool of each claude.ai connector."""
    return ", ".join((tools, SEARCH, *(f"{CONNECTOR_PREFIX}{server}__*" for server in CONNECTORS)))

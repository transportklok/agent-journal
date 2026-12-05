from journal.support.option import Option


class CallsOptions:
    BRIEFING_MESSAGES = Option("calls.briefing_messages", "Chat messages in a call briefing", "How many of the latest chat messages the briefing Journal Voice answers from carries", 100, unit="messages")

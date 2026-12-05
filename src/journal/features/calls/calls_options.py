from journal.support.option import Option


class CallsOptions:
    RECENT_DAYS = Option("calls.recent_days", "Days a call briefing looks back", "How far back the briefing Journal Voice answers from reaches for finished work and decisions", 2, unit="days")

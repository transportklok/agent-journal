import threading
from contextlib import contextmanager
from typing import Iterator

# the viewer's reads answered at one time; the rest wait their turn, so a busy dashboard never crowds out a hook
VIEWER_SLOTS = 4
# the longest a viewer's read waits for the hooks in flight to be answered before it starts beside them
HOOK_YIELD_SECONDS = 1.0


class RequestLanes:
    """Hooks are answered the moment they arrive; a viewer's read starts once the hooks in flight are answered, or HOOK_YIELD_SECONDS have passed, and only while fewer than VIEWER_SLOTS others run, or none while a hook is still answered."""

    def __init__(self) -> None:
        self._turn = threading.Condition()
        self._hooks = 0
        self._viewers = 0

    @contextmanager
    def hook(self) -> Iterator[None]:
        with self._turn:
            self._hooks += 1
        try:
            yield
        finally:
            with self._turn:
                self._hooks -= 1
                self._turn.notify_all()

    @contextmanager
    def viewer(self) -> Iterator[None]:
        with self._turn:
            self._turn.wait_for(lambda: self._hooks == 0, HOOK_YIELD_SECONDS)
            self._turn.wait_for(lambda: self._viewers < (VIEWER_SLOTS if self._hooks == 0 else 1))
            self._viewers += 1
        try:
            yield
        finally:
            with self._turn:
                self._viewers -= 1
                self._turn.notify_all()

    def hooks_in_flight(self) -> int:
        with self._turn:
            return self._hooks

    def viewers_running(self) -> int:
        with self._turn:
            return self._viewers

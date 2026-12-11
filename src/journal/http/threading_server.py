import selectors
import socket
import sys
import threading
import time
from http.server import ThreadingHTTPServer


class ThreadingServer(ThreadingHTTPServer):
    """A threading HTTP server whose loop sleeps on its socket and a wake socket, never on a poll, so a shutdown returns at once."""

    daemon_threads = True
    request_queue_size = 128

    def __init__(self, address: tuple[str, int], handler: type) -> None:
        self._wake, self._woken = socket.socketpair()
        self._stopping, self._stopped = threading.Event(), threading.Event()
        self._ready_at = time.time()
        super().__init__(address, handler)

    def serve_requests(self) -> None:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(self, selectors.EVENT_READ)
                selector.register(self._woken, selectors.EVENT_READ)
                while not self._stopping.is_set():
                    if any(key.fileobj is self for key, _ in selector.select()) and not self._stopping.is_set():
                        self._ready_at = time.time()
                        self.handle_request()
        finally:
            self._stopped.set()

    def get_request(self):
        accepted = super().get_request()
        timings = getattr(self.RequestHandlerClass, "timings", None)
        if timings is not None:
            timings.accept_wait(time.time() - self._ready_at)
        return accepted

    def handle_error(self, request, client_address) -> None:
        timings = getattr(self.RequestHandlerClass, "timings", None)
        if timings is None:
            return super().handle_error(request, client_address)
        timings.connection_error(client_address, sys.exc_info()[1])

    def shutdown(self) -> None:
        self._stopping.set()
        self._wake.send(b"\0")
        self._stopped.wait()

    def server_close(self) -> None:
        super().server_close()
        self._wake.close()
        self._woken.close()

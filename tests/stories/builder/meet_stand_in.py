import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

VALID_REFRESH = "refresh-valid"


class MeetStandIn:
    """Google's OAuth token and Meet spaces endpoints on a local port, for a story: a refresh token is accepted only when it is VALID_REFRESH, and each spaces.create makes a new Meet and is counted."""

    def __init__(self) -> None:
        self.spaces: list[str] = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def handler(self) -> type[BaseHTTPRequestHandler]:
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
                if self.path == "/token":
                    form = parse_qs(body)
                    if form.get("refresh_token") == [VALID_REFRESH]:
                        return self.answer(200, {"access_token": "access-1", "expires_in": 3599, "token_type": "Bearer"})
                    return self.answer(400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
                if self.path == "/v2/spaces" and self.headers.get("Authorization") == "Bearer access-1":
                    code = f"abc-defg-{len(stand_in.spaces):03d}"
                    stand_in.spaces.append(code)
                    return self.answer(200, {"name": f"spaces/s{len(stand_in.spaces)}", "meetingUri": f"https://meet.google.com/{code}", "meetingCode": code})
                return self.answer(401, {"error": {"code": 401, "status": "UNAUTHENTICATED"}})

            def answer(self, status: int, body: dict) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args) -> None:
                return

        return Handler

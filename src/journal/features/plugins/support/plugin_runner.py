import json
import os
import selectors
import signal
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable

from journal.config import Config
from journal.support.hook_timings import HookTimings
from journal.features.plugins.support.plugin_fault import PluginFault
from journal.features.plugins.support.window_missed import WindowMissed
from journal.features.plugins.support.plugin_folders import PluginFolders
from journal.features.plugins.support.plugin_settings import PluginSettings
from journal.support.login_path import LoginPath
from journal.support.plugin_tokens import PluginTokens
from journal.features.plugins.support.protocol import Protocol
from journal.models.plugin import Plugin
from journal.features.plugins.support.plugin_answer import PluginAnswer

PASSED_VARIABLES = ("HOME", "LANG", "LC_ALL", "TMPDIR", "USER")
# a service socket that is gone or dropped the connection, as a service exiting or restarting leaves it: the plugin's program answers instead
READ_BYTES = 65536
# the most heap a plugin's node may take: left to the plugin, a judge sizes it from the whole container and grows to gigabytes it never needs
PLUGIN_NODE_OPTIONS = "--max-old-space-size=2048"
SOCKET_FAILURES = (ConnectionRefusedError, FileNotFoundError, BrokenPipeError, ConnectionResetError)


class PluginRunner:
    """Runs a plugin's program for one event: the line on its input, in its own folder and process group, with a clean environment that names the journal and the plugin and has the user's login shell's PATH, and at most the time it is given, each line it prints that holds a status reported as it comes; a plugin with a service is asked on its socket first, and its program answers when the socket is gone or drops the connection, the supervisor starting the service again by its restart rule."""

    def __init__(self, config: Config, folders: PluginFolders, tokens: PluginTokens, protocol: Protocol, settings: PluginSettings, login_path: LoginPath, timings: HookTimings) -> None:
        self.config, self.folders, self.tokens, self.protocol, self.settings, self.login_path, self.timings = config, folders, tokens, protocol, settings, login_path, timings

    def ask(self, plugin: Plugin, environment: str, line: str, window: float, report: Callable[[str], None] | None = None) -> PluginAnswer:
        with self.timings.busy(f"plugin:{plugin.name}"):
            return self.asked(plugin, environment, line, window, report)

    def asked(self, plugin: Plugin, environment: str, line: str, window: float, report: Callable[[str], None] | None = None) -> PluginAnswer:
        subscribed = self.folders.socket(plugin, environment)
        if any(s.answers for s in plugin.manifest.services) and subscribed.is_socket():
            try:
                return self.service_run(subscribed, line, window)
            except SOCKET_FAILURES:
                return self.program_run(plugin, environment, line, window, report)
        return self.program_run(plugin, environment, line, window, report)

    def service_run(self, subscribed, line: str, window: float) -> PluginAnswer:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as link:
            link.settimeout(window)
            try:
                link.connect(str(subscribed))
                link.sendall((line + "\n").encode())
                answer = link.makefile("rb").readline().decode()
            except TimeoutError as late:
                raise WindowMissed(f"its service gave no answer within {window * 1000:.0f} ms, its hold window") from late
            except SOCKET_FAILURES:
                raise
            except OSError as failed:
                raise PluginFault(f"its service did not answer on its socket: {failed}") from failed
            if not answer:
                raise ConnectionResetError("the service closed its socket without an answer")
            return self.protocol.parsed_answer(answer)

    def program_run(self, plugin: Plugin, environment: str, line: str, window: float, report: Callable[[str], None] | None = None) -> PluginAnswer:
        folder = self.folders.folder(plugin)
        with tempfile.TemporaryFile("w+", dir=self.config.home / "runtime") as input_file, tempfile.TemporaryFile("w+", dir=self.config.home / "runtime") as error_file:
            input_file.write(line + "\n")
            input_file.seek(0)
            process = subprocess.Popen([str(folder / plugin.manifest.program)], cwd=folder, env=self.environment(plugin, environment), stdin=input_file, stdout=subprocess.PIPE, stderr=error_file, bufsize=0, start_new_session=True)
            try:
                output = self.read_output(process, window, report)
            except WindowMissed:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
            finally:
                process.stdout.close()
            error_file.seek(0)
            if process.returncode != 0:
                raise PluginFault(f"it exited with {process.returncode}: {error_file.read().strip()[-300:]}")
        return self.protocol.parsed_answer(output)

    def read_output(self, process: subprocess.Popen, window: float, report: Callable[[str], None] | None) -> str:
        deadline, lines, buffer = time.monotonic() + window, [], b""
        with selectors.DefaultSelector() as readable:
            readable.register(process.stdout, selectors.EVENT_READ)
            while True:
                wait_seconds = deadline - time.monotonic()
                if wait_seconds <= 0 or not readable.select(wait_seconds):
                    raise WindowMissed(f"it gave no answer within {window * 1000:.0f} ms, its hold window")
                data = os.read(process.stdout.fileno(), READ_BYTES)
                if not data:
                    break
                *complete, buffer = (buffer + data).split(b"\n")
                for line in complete:
                    lines.append(line.decode(errors="replace"))
                    self.report_status(lines[-1], report)
        lines.append(buffer.decode(errors="replace"))
        try:
            process.wait(timeout=max(deadline - time.monotonic(), 0.001))
        except subprocess.TimeoutExpired as late:
            raise WindowMissed(f"it gave no answer within {window * 1000:.0f} ms, its hold window") from late
        return "\n".join(lines)

    def report_status(self, line: str, report: Callable[[str], None] | None) -> None:
        if report and (status := self.protocol.line_status(line)):
            report(status)

    def shell(self, plugin: Plugin, environment: str, line: str, seconds: float) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", "-c", line], cwd=self.folders.folder(plugin), env=self.environment(plugin, environment), capture_output=True, text=True, timeout=seconds)

    def environment(self, plugin: Plugin, environment: str) -> dict[str, str]:
        settings = self.folders.settings(plugin)
        settings.write_text(json.dumps(plugin.settings))
        port = self.config.port_file.read_text().strip() if self.config.port_file.is_file() else str(self.config.port)
        return {key: os.environ[key] for key in PASSED_VARIABLES if key in os.environ} | {
            "PATH": os.pathsep.join([str(self.config.home / "bin"), self.login_path.value()]),
            "JOURNAL_ROOT": str(self.config.root),
            "JOURNAL_URL": f"http://127.0.0.1:{port}",
            "JOURNAL_ENV": environment,
            "JOURNAL_PLUGIN": plugin.name,
            "JOURNAL_PLUGIN_TOKEN": self.tokens.build(plugin.name),
            "JOURNAL_PLUGIN_DIR": str(self.folders.folder(plugin)),
            "JOURNAL_PLUGIN_DATA": str(self.folders.data(plugin)),
            "JOURNAL_SETTINGS": str(settings),
            "NODE_OPTIONS": PLUGIN_NODE_OPTIONS,
        } | self.settings.supplied(plugin)

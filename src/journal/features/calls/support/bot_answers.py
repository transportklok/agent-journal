import logging
import re
import subprocess

from journal.support.rejection import Rejection

CONTAINER = re.compile(r"journal-voice-call-[0-9]+")
QUESTION_ID = re.compile(r"[A-Za-z0-9_-]+")


class BotAnswers:
    """Puts an answer in a running bot container, where the bot speaks it."""

    def put(self, container: str, question_id: str, text: str) -> None:
        if not CONTAINER.fullmatch(container) or not QUESTION_ID.fullmatch(question_id):
            raise Rejection(f"{container!r} with question {question_id!r} is no bot container and question of a call")
        path = f"/gl-io/answers/{question_id}"
        try:
            subprocess.run(["docker", "exec", "-i", container, "sh", "-c", 'mkdir -p /gl-io/answers && cat > "$1.tmp" && mv "$1.tmp" "$1.txt"', "sh", path], input=text + "\n", text=True, check=True, capture_output=True, timeout=10)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as failure:
            logging.getLogger(__name__).warning("the answer to question %s of %s was kept in the journal but not given to the bot, whose container has ended: %s", question_id, container, failure)

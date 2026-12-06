import subprocess


class BotAnswers:
    """Puts an answer in a running bot container, where the bot speaks it."""

    def put(self, container: str, question_id: str, text: str) -> None:
        path = f"/gl-io/answers/{question_id}"
        subprocess.run(["docker", "exec", "-i", container, "sh", "-c", f"mkdir -p /gl-io/answers && cat > {path}.tmp && mv {path}.tmp {path}.txt"], input=text + "\n", text=True, check=True, timeout=10)

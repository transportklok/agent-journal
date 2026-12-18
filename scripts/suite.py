"""Runs the test suite: a run naming at most a few single tests by id is one pytest run that counts its finished tests against its total as it goes; any other run naming tests, folders or options, and the whole suite, is split into shards run side by side, one per core but two, and their outcomes added up; --update-matrix runs the update matrix in five shards instead and writes the version the tree is about to become to update_steps.json as a step or as no step, unless JOURNAL_SKIP_UPDATE_MATRIX is set, which writes it as no step, or that version is tagged already, which refuses the run; a run of the simulator's files runs at a lower priority."""
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTEST = [sys.executable, "-m", "pytest", "-p", "no:warnings"]
SHARD_VARIABLE = "JOURNAL_TEST_SHARD"
TALLY_VARIABLE = "JOURNAL_TEST_TALLY"
SPARE_CORES = 2
MOST_SHARDS = 4
# what one shard holds in memory, measured at about 210 MB a shard process and 150 MB a booted module journal, with room to spare
SHARD_BYTES = 300 * 2**20
# the pages macOS can hand a new process without swapping
RECLAIMABLE_PAGES = ("free", "inactive", "speculative")
SHARD_TIMEOUT_SECONDS = 600
COUNTS = re.compile(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)")
FAILURE_START = re.compile(r"^(=+ (FAILURES|ERRORS) =+|_{3,} .+ _{3,})$")
SUMMARY_START = re.compile(r"^=+ short test summary info =+$")
PERCENT = re.compile(r"\[\s*(\d+)%\]")
COLLECTED = re.compile(r"collected (\d+) items?(?: / (\d+) deselected)?")
RESULT_LINE = re.compile(r"^(?:tests/\S+ )?([.FEsxX]+)(?=\s*\[\s*\d+%\]|\s*$|\S)")
PROGRESS_SECONDS = 2.0
HEARTBEAT_SECONDS = 10.0
DURATIONS_FILE = ROOT / ".journal" / "runtime" / "suite-durations.json"
DURATIONS_IN_VARIABLE = "JOURNAL_TEST_DURATIONS_IN"
DURATIONS_OUT_VARIABLE = "JOURNAL_TEST_DURATIONS_OUT"
# every test of the last sharded run with its seconds, slowest first, and how many of them the run's end names
SLOWEST_FILE = ROOT / ".journal" / "runtime" / "suite-slowest.txt"
SLOWEST_SHOWN = 20
MATRIX_OPTION = "--update-matrix"
# the stories alone, sharded, with their overlay checked over every shard
STORIES_OPTION = "--stories"
STORIES_FOLDER = "tests/stories"
# the merged record of the last story run, read by scripts/old_test_coverage.py
STORY_RECORD_FILE = ROOT / ".journal" / "runtime" / "story-record.json"
MATRIX_FILE = "tests/update_matrix_run.py"
MATRIX_SHARDS = 5
MATRIX_SKIP_VARIABLE = "JOURNAL_SKIP_UPDATE_MATRIX"
# the most single tests named by id that run as one process, not in shards
FEW_TESTS = 3
# a shard's own lines are read for its counts, never shown, so a quiet option that would drop its summary line is left out
QUIET_OPTIONS = ("-q", "--quiet")


def shard_count(available: int) -> int:
    return max(1, min(core_shards(), available // SHARD_BYTES))


def core_shards() -> int:
    return max(1, min(MOST_SHARDS, (os.cpu_count() or 2) - SPARE_CORES))


def available_bytes() -> int:
    meminfo = Path("/proc/meminfo")
    return meminfo_available(meminfo.read_text()) if meminfo.is_file() else vm_stat_available(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout)


def meminfo_available(text: str) -> int:
    return int(re.search(r"^MemAvailable:\s+(\d+) kB", text, re.M).group(1)) * 1024


def vm_stat_available(text: str) -> int:
    page = int(re.search(r"page size of (\d+) bytes", text).group(1))
    return page * sum(int(re.search(rf"^Pages {kind}:\s+(\d+)\.", text, re.M).group(1)) for kind in RECLAIMABLE_PAGES)


def memory_line(count: int, available: int) -> str:
    return f"the suite takes {count} shards, not {core_shards()}: only {available // 2**20} MB of memory is free, and a shard takes about {SHARD_BYTES // 2**20} MB"


def started(index: int, count: int, folder: Path, arguments: tuple[str, ...] = (), variables: dict[str, str] | None = None) -> tuple[subprocess.Popen, Path]:
    output = folder / f"shard-{index}.txt"
    environ = {**os.environ, **(variables or {}), SHARD_VARIABLE: f"{index}/{count}", "PYTHONUNBUFFERED": "1", DURATIONS_IN_VARIABLE: str(DURATIONS_FILE), DURATIONS_OUT_VARIABLE: str(folder / f"shard-{index}.seconds.json")}
    process = subprocess.Popen([*PYTEST, *arguments], cwd=ROOT, env=environ, stdout=output.open("w"), stderr=subprocess.STDOUT)
    return process, output


def outcome(text: str) -> dict[str, int]:
    last = next((line for line in reversed(text.splitlines()) if COUNTS.search(line) and " in " in line), "")
    counts: dict[str, int] = {}
    for number, word in COUNTS.findall(last):
        name = "errors" if word.startswith("error") else word
        counts[name] = counts.get(name, 0) + int(number)
    return counts


def failure_lines(text: str) -> list[str]:
    lines, keeping = [], False
    for line in text.splitlines():
        if line.startswith("story paths, failed:"):
            lines.append(line)
            continue
        if FAILURE_START.match(line) or SUMMARY_START.match(line):
            keeping = True
        if keeping and COUNTS.search(line) and " in " in line and line.startswith("="):
            break
        if keeping:
            lines.append(line)
    return lines


def shard_progress(output: Path) -> tuple[int, int]:
    text = output.read_text()
    collected = COLLECTED.search(text)
    total = int(collected[1]) - int(collected[2] or 0) if collected else 0
    done = sum(len(match[1]) for line in text.splitlines() if (match := RESULT_LINE.match(line)))
    return min(done, total), total


def progress_shown(shards: list[tuple[subprocess.Popen, Path]]) -> None:
    shown, began, last_shown = -1, time.monotonic(), 0.0
    while any(process.poll() is None for process, _ in shards) and time.monotonic() - began < SHARD_TIMEOUT_SECONDS:
        counts = [shard_progress(output) for _, output in shards]
        finished, total = sum(done for done, _ in counts), sum(whole for _, whole in counts)
        percent = 100 * finished // total if total else 0
        if total and (percent != shown or time.monotonic() - last_shown >= HEARTBEAT_SECONDS):
            print(ending_line(shards) if finished >= total and percent == shown else progress_line(finished, total), flush=True)
            shown, last_shown = percent, time.monotonic()
        time.sleep(PROGRESS_SECONDS)


# every test has finished and the run waits for shards still ending, named so a card at 100% says what it waits on
def ending_line(shards: list[tuple[subprocess.Popen, Path]]) -> str:
    running = [str(index) for index, (process, _) in enumerate(shards) if process.poll() is None]
    return f"every test finished; waiting for shard {', '.join(running)} to end"


def progress_line(finished: int, total: int) -> str:
    return f"running tests [{100 * finished // total if total else 0:3d}%] {finished} of {total} finished"


def durations_kept(folder: Path) -> None:
    seconds = json.loads(DURATIONS_FILE.read_text()) if DURATIONS_FILE.is_file() else {}
    for path in folder.glob("shard-*.seconds.json"):
        seconds.update(json.loads(path.read_text()))
    DURATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    DURATIONS_FILE.write_text(json.dumps(seconds))


def slowest_shown(folder: Path) -> None:
    seconds: dict[str, float] = {}
    for path in folder.glob("shard-*.seconds.json"):
        seconds.update(json.loads(path.read_text()))
    ranked = sorted(seconds.items(), key=lambda pair: pair[1], reverse=True)
    lines = [f"{taken:8.2f} s  {test}" for test, taken in ranked]
    SLOWEST_FILE.write_text("\n".join(lines) + "\n")
    print(f"the {min(SLOWEST_SHOWN, len(lines))} slowest tests, every one in {SLOWEST_FILE.relative_to(ROOT)}:", flush=True)
    for line in lines[:SLOWEST_SHOWN]:
        print(line, flush=True)


def whole_suite() -> int:
    with tempfile.TemporaryDirectory() as folder:
        available = available_bytes()
        count = shard_count(available)
        if count < core_shards():
            print(memory_line(count, available), flush=True)
        return 1 if sharded_run(Path(folder), count, (), "the suite") else 0


# the stories alone, in shards
def story_run(options: tuple[str, ...]) -> int:
    return chosen_run((STORIES_FOLDER, *options), "the stories")


# chosen tests in shards, as the whole suite runs: each shard keeps its share of the same selection, and each writes what its stories leave to be checked, the paths laid over each other here once every shard has ended
def chosen_run(arguments: tuple[str, ...], name: str) -> int:
    with tempfile.TemporaryDirectory() as folder:
        records = Path(folder) / "story-records"
        records.mkdir()
        failed = sharded_run(Path(folder), shard_count(available_bytes()), arguments, name, {story_record_module().STORY_RECORDS_VARIABLE: str(records)})
        record_class = story_record_module().StoryRunRecord
        record = record_class.merged([record_class.loaded(path) for path in sorted(records.glob("*.json"))])
        record.saved(STORY_RECORD_FILE)
        for line, _ in record.report_lines():
            print(line)
        return 1 if failed or record.failures() else 0


# the story record lives beside the stories in tests/, which reads the journal's own source
def story_record_module():
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    return importlib.import_module("tests.stories.builder.story_run_record")


# every pair of releases is a test of its own, so the update matrix splits over a few processes however many cores there are
def update_matrix(release) -> int:
    if os.environ.get(MATRIX_SKIP_VARIABLE):
        print(f"the update matrix is skipped: {MATRIX_SKIP_VARIABLE} is set, so {release.version} is written as no step", flush=True)
        release.skipped()
        return 0
    if release.is_tagged():
        print(f"the update matrix is refused: v{release.version} is tagged already, so this tree is not the release it would record; raise the version in src/journal/version.py first", flush=True)
        return 1
    with tempfile.TemporaryDirectory() as folder:
        failed = sharded_run(Path(folder), MATRIX_SHARDS, (MATRIX_FILE,), "the update matrix")
    if failed:
        release.failed()
        return 1
    release.passed()
    return 0


# the release's record lives beside the matrix in tests/, which reads the journal's own source
def update_release():
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    return importlib.import_module("tests.update_release").UpdateRelease.current()


def sharded_run(folder: Path, count: int, arguments: tuple[str, ...], name: str, variables: dict[str, str] | None = None) -> bool:
    began = time.monotonic()
    shards = [started(index, count, folder, arguments, variables) for index in range(count)]
    print(f"running {name} in {count} shards side by side", flush=True)
    progress_shown(shards)
    totals: dict[str, int] = {}
    failures: list[str] = []
    for done, (process, output) in enumerate(shards, start=1):
        try:
            process.wait(timeout=SHARD_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            failures.append(f"shard {done - 1} ran past {SHARD_TIMEOUT_SECONDS} seconds and was stopped")
        text = output.read_text()
        for key, number in outcome(text).items():
            totals[key] = totals.get(key, 0) + number
        failures.extend(failure_lines(text))
        took = next((line.rsplit(" in ", 1)[-1] for line in reversed(text.splitlines()) if COUNTS.search(line) and " in " in line), "")
        print(f"shards finished {done}/{count} [{round(100 * done / count):3d}%], shard {done - 1} in {took}", flush=True)
    durations_kept(folder)
    slowest_shown(folder)
    for line in failures:
        print(line)
    summary = ", ".join(f"{totals[key]} {key}" for key in ("failed", "errors", "passed", "skipped") if totals.get(key))
    print(f"{summary or 'no tests ran'} in {time.monotonic() - began:.2f}s")
    return bool(totals.get("failed") or totals.get("errors") or any(process.returncode not in (0, 5) for process, _ in shards))


# a run of a few single tests named by id starts quicker as one process than as shards that each boot a journal
def is_sharded(arguments: list[str]) -> bool:
    named = [argument for argument in arguments if not argument.startswith("-")]
    return not (named and len(named) <= FEW_TESTS and all("::" in argument for argument in named) and "-k" not in arguments)


def scoped_command(arguments: list[str]) -> list[str]:
    return [*PYTEST, *arguments]


def scoped_run(arguments: list[str]) -> int:
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "run.txt"
        process = subprocess.Popen(scoped_command(arguments), cwd=ROOT, env={**os.environ, "PYTHONUNBUFFERED": "1", TALLY_VARIABLE: "1"}, stdout=output.open("w"), stderr=subprocess.STDOUT)
        progress_shown([(process, output)])
        try:
            process.wait(timeout=SHARD_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            print(f"the run went past {SHARD_TIMEOUT_SECONDS} seconds and was stopped")
        print(progress_line(*shard_progress(output)), flush=True)
        print(output.read_text(), end="", flush=True)
        return process.returncode


def main(arguments: list[str]) -> int:
    if arguments[:1] == [STORIES_OPTION]:
        return story_run(tuple(arguments[1:]))
    if arguments == [MATRIX_OPTION]:
        return update_matrix(update_release())
    if arguments and is_sharded(arguments):
        return chosen_run(tuple(argument for argument in arguments if argument not in QUIET_OPTIONS), "the chosen tests")
    if arguments:
        return scoped_run(arguments)
    return whole_suite()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

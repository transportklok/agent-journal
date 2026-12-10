"""The line-by-line reader of a running check's output gives the progress the whole-output reading gives, at a cost that does not grow with the output."""
import time

from journal.features.checks.support.check_output import CheckOutput, OutputReader

SAMPLES = [
    "collecting ...\ncollected 12 items\n\ntests/a.py ....F.    [ 50%]\ntests/b.py ..s...    [100%]\n",
    "step 3/10 done\nstep 7/10 done\nlast line\n",
    "building\n 10%\n 40%\n 75%\nnearly\n",
    "nothing to count here\n" * 50,
    "[3 items]\n...\n..\n",
]


def read(output: str):
    reader = OutputReader()
    for line in output.splitlines(keepends=True):
        reader.read(line)
    return reader.progress(1.0)


def test_the_reader_gives_the_progress_the_whole_output_gives():
    for output in SAMPLES:
        whole, lines = CheckOutput.progress(output, 1.0), read(output)
        assert (lines.finished_count, lines.total, lines.percent, lines.output) == (whole.finished_count, whole.total, whole.percent, whole.output), output


def test_reading_a_long_output_again_each_second_does_not_rescan_it():
    """10 Dec: three long checks re-scanned their whole output every second and the journal's pages waited seconds on them."""
    reader = OutputReader()
    for n in range(200_000):
        reader.read(f"line {n} of a long run\n")
    started = time.perf_counter()
    for _ in range(100):
        reader.progress(1.0)
    assert time.perf_counter() - started < 0.5, "a hundred progress reads of a 200,000-line run stay cheap"

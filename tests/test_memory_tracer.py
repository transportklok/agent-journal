import tracemalloc

from journal.features.faults.support.memory_tracer import MemoryTracer


def test_a_look_names_the_line_that_allocated_what_grew_since_the_look_before():
    tracer = MemoryTracer()
    tracer.started()
    try:
        kept = [bytes(1024) for _ in range(2000)]
        grown = tracer.grown("lineno")
        top = grown[0].traceback[0]
        assert top.filename == __file__ and top.lineno == 10, "the list comprehension's line allocated the most"
        assert grown[0].size_diff >= 2000 * 1024
        assert not [stat for stat in tracer.grown("lineno") if stat.traceback[0].filename == __file__ and stat.size_diff > 1024], "what was kept already is no growth at the next look"
        assert kept
    finally:
        tracer.stopped()
    assert not tracer.is_tracing()


def test_between_looks_the_tracer_keeps_totals_per_line_and_stack_not_one_entry_per_live_block():
    tracer = MemoryTracer()
    kept = [bytes(64) for _ in range(50000)]
    tracer.started()
    try:
        held = sum(len(totals) for totals in tracer.previous.values())
        assert held < 5000, f"{held} totals held for 50000 live blocks: the tracer must not keep a trace per block"
        assert not [value for value in vars(tracer).values() if isinstance(value, tracemalloc.Snapshot)], "no snapshot outlives a look"
        more = [bytes(1024) for _ in range(1000)]
        by_stack = tracer.grown("traceback")
        assert by_stack and by_stack[0].size_diff >= 1000 * 1024, "a look by stack compares with the stack totals of the look before"
        assert more and kept
    finally:
        tracer.stopped()

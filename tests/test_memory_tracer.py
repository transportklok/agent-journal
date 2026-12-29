from journal.features.faults.support.memory_tracer import MemoryTracer


def test_a_look_names_the_line_that_allocated_what_grew_since_the_look_before():
    tracer = MemoryTracer()
    tracer.started()
    try:
        kept = [bytes(1024) for _ in range(2000)]
        grown = tracer.grown("lineno")
        top = grown[0].traceback[0]
        assert top.filename == __file__ and top.lineno == 8, "the list comprehension's line allocated the most"
        assert grown[0].size_diff >= 2000 * 1024
        assert not [stat for stat in tracer.grown("lineno") if stat.traceback[0].filename == __file__ and stat.size_diff > 1024], "what was kept already is no growth at the next look"
        assert kept
    finally:
        tracer.stopped()
    assert not tracer.is_tracing()

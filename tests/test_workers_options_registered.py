"""Every option WorkersOptions defines is registered by the workers feature, so journal settings can show and set it."""
from journal.features.workers.feature import Workers
from journal.features.workers.workers_options import WorkersOptions
from journal.support.option import Option


def test_every_workers_option_is_registered_in_the_workers_feature():
    defined = {value.key for value in vars(WorkersOptions).values() if isinstance(value, Option)}
    registered = {option.key for option in Workers.options}
    assert defined - registered == set()

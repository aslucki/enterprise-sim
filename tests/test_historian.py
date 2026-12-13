from datetime import UTC, datetime

from opslab.historian import Recorder


def test_changes_are_stored_with_the_simulated_time_and_the_clock_is_not_a_signal_of_its_own():
    recorder = Recorder("L2", database=object())
    now = datetime(2026, 12, 13, 18, tzinfo=UTC)

    changes = [("Main.State1", 1), ("Main.Running.ET", 4.0), ("Main.Clock", 4000), ("Main.Push", True)]

    rows = recorder.rows([(now, tag, value) for tag, value in changes])

    assert rows == [(now, 4000, "L2", "Main.State1", 1.0), (now, 4000, "L2", "Main.Push", 1.0)]

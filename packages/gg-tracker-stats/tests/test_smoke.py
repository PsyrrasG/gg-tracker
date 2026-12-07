import gg_tracker_stats


def test_version_is_a_non_empty_string() -> None:
    assert isinstance(gg_tracker_stats.__version__, str)
    assert gg_tracker_stats.__version__

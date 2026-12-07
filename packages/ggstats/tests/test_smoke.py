import ggstats


def test_version_is_a_non_empty_string() -> None:
    assert isinstance(ggstats.__version__, str)
    assert ggstats.__version__

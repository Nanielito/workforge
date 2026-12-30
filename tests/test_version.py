from importlib.metadata import version

import workforge


def test_version_matches_installed_distribution() -> None:
    assert workforge.__version__ == version("workforge")

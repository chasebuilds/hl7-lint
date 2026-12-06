import shutil
from pathlib import Path

import pytest

from hl7_lint.analysis import analyze_files
from hl7_lint.demo import build

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def demo():
    return build()


@pytest.fixture(scope="session")
def demo_an(demo):
    return analyze_files(list(demo.files.items()))


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("demo") / "demo"
    from hl7_lint.cli import main

    assert main(["demo", str(d)]) == 0
    return d


@pytest.fixture
def work(tmp_path):
    return tmp_path


@pytest.fixture(scope="session")
def example_copy(tmp_path_factory):
    d = tmp_path_factory.mktemp("example")
    shutil.copytree(ROOT / "examples" / "demo", d / "demo")
    return d / "demo"

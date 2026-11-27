from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"


@pytest.fixture
def data_dir() -> Path:
    return DATA


@pytest.fixture
def flex_file() -> Path:
    """A real FLEx export (phrases are written <word> inside <phrases>)."""
    return DATA / "EmeldByFlex.xml"


@pytest.fixture
def tiny_file() -> Path:
    return DATA / "tiny.emeld.xml"


@pytest.fixture
def emeld_file() -> Path:
    return DATA / "test.emeld.xml"


@pytest.fixture
def eaf_file() -> Path:
    return DATA / "BEJ_MV_CONV_01_RICH.EAF"

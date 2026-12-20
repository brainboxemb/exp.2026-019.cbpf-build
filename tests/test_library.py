import pytest
from demo_library import volume


def test_volume():
    assert volume(10, 20, 30) == 6000


def test_invalid_dimension():
    with pytest.raises(ValueError):
        volume(10, 0, 30)

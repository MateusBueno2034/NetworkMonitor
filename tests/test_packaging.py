from pathlib import Path

import pytest

from scripts.build_windows import is_notice


@pytest.mark.parametrize(("path", "expected"), [
    ("numpy.dist-info/licenses/LICENSE.txt", True),
    ("numpy.dist-info/licenses/vendor/dragon4_LICENSE.txt", True),
    ("fonttools.dist-info/LICENSE.external", True),
    ("packaging/licenses/__pycache__/_spdx.cpython-314.pyc", False),
    ("packaging/licenses/__pycache__/LICENSE.txt", False),
    ("packaging/licenses/_spdx.py", False),
    ("example.dist-info/licenses/generated.pyc", False),
    ("../example.dist-info/licenses/LICENSE", False),
    ("/example.dist-info/licenses/LICENSE", False),
])
def test_notice_selection(path: str, expected: bool) -> None:
    assert is_notice(Path(path)) is expected

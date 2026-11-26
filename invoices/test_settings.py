import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("debug", "verifactu_env", "returncode"),
    [
        ("True", "production", 1),
        ("False", "production", 0),
        ("True", "test", 0),
    ],
)
def test_production_verifactu_requires_debug_off(debug, verifactu_env, returncode):
    result = subprocess.run(
        [sys.executable, "-c", "import invoices.settings"],
        cwd=Path(__file__).resolve().parent.parent,
        env={**os.environ, "DEBUG": debug, "VERIFACTU_ENV": verifactu_env},
        capture_output=True,
    )
    assert result.returncode == returncode

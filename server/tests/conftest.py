import os
import sys
import tempfile
from pathlib import Path

# Point the app at a throwaway home BEFORE any server module import so no
# test touches the real data/workspace dirs.
_test_home = Path(tempfile.mkdtemp(prefix="geezcode-test-")).resolve()
os.environ["GEEZCODE_HOME"] = str(_test_home)

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest


@pytest.fixture(autouse=True)
def _clean_state():
    from server import security, storage
    for f in storage.config.PROJECTS_DIR.glob("*.json"):
        f.unlink(missing_ok=True)
    if storage.config.SETTINGS_FILE.exists():
        storage.config.SETTINGS_FILE.unlink()
    for f in (storage.config.DATA_DIR / "users").glob("*.json"):
        f.unlink(missing_ok=True)
    for f in (storage.config.DATA_DIR / "users").glob("*/settings.json"):
        f.unlink(missing_ok=True)
    for f in (storage.config.DATA_DIR / "users").glob("*/projects/*.json"):
        f.unlink(missing_ok=True)
    for f in (storage.config.DATA_DIR / "users").glob("*/workspace/*"):
        import shutil
        shutil.rmtree(f, ignore_errors=True)
    security.reset_rate_limits()
    yield

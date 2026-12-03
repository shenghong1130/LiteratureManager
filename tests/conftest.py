import os
import tempfile
from pathlib import Path

# Test fixtures and synthetic protocol responses NEVER enter the user's library.
TEST_ROOT = Path(tempfile.mkdtemp(prefix='文献测试-',dir=Path(__file__).resolve().parents[1]/'tmp'))
os.environ['LM_DATA_DIR'] = str(TEST_ROOT/'data')
os.environ['LM_CONFIG_DIR'] = str(TEST_ROOT/'config')
os.environ.pop('LM_API_KEY',None)

import pytest
from fastapi.testclient import TestClient
from app.backend.main import app
from app.backend.core import CONFIG, ROOT, init

@pytest.fixture(scope='session')
def client():
    init()
    import shutil
    shutil.copy(ROOT/'config/translation_prompt.txt',CONFIG/'translation_prompt.txt')
    shutil.copy(ROOT/'config/glossary.json',CONFIG/'glossary.json')
    with TestClient(app) as c:
        yield c

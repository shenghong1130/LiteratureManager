"""Local storage, SQLite and secret handling. All paths use pathlib."""
import base64
import ctypes
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / '.env')
DATA = Path(os.getenv('LM_DATA_DIR', str(ROOT / 'data'))).resolve()
CONFIG = Path(os.getenv('LM_CONFIG_DIR', str(ROOT / 'config'))).resolve()
LOCK = threading.RLock()
SUMMARY = '\n\n'.join('## ' + h + '\n' for h in ['基本信息', '研究背景', '核心创新点', '研究方法', '实验设计', '实验结果', '局限性', '对自己研究的启发', '可复现性分析'])

def now():
    return datetime.now(timezone.utc).isoformat()

def atomic_text(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(value, encoding='utf-8')
    tmp.replace(path)

def write_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2))

def folder(pid):
    # Never use a client supplied identifier as a filesystem path.
    if not __import__('re').fullmatch(r'[0-9a-f]{32}', pid):
        raise ValueError('文献 ID 无效')
    return DATA / 'library' / pid

@contextmanager
def db():
    con = sqlite3.connect(DATA / 'library.db', timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def init():
    for p in [DATA / 'library', DATA / 'cache', DATA / 'backups', CONFIG]:
        p.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS folders(id TEXT PRIMARY KEY, name TEXT NOT NULL, parent_id TEXT REFERENCES folders(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS papers(
          id TEXT PRIMARY KEY, title TEXT NOT NULL, authors TEXT DEFAULT '', year TEXT DEFAULT '', doi TEXT DEFAULT '',
          keywords TEXT DEFAULT '', hash TEXT UNIQUE NOT NULL, pages INTEGER NOT NULL, favorite INTEGER DEFAULT 0,
          page INTEGER DEFAULT 1, progress REAL DEFAULT 0, created_at TEXT NOT NULL, last_read TEXT,
          translated_source TEXT DEFAULT '');
        CREATE UNIQUE INDEX IF NOT EXISTS paper_doi ON papers(doi) WHERE doi != '';
        CREATE TABLE IF NOT EXISTS paper_folders(paper_id TEXT REFERENCES papers(id) ON DELETE CASCADE,
          folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE, PRIMARY KEY(paper_id,folder_id));
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, paper_id TEXT REFERENCES papers(id) ON DELETE CASCADE,
          status TEXT NOT NULL, pages TEXT NOT NULL, options TEXT NOT NULL, completed INTEGER DEFAULT 0,
          total INTEGER DEFAULT 0, error TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chunks(job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE, id TEXT NOT NULL,
          source_page INTEGER NOT NULL, source TEXT NOT NULL, translated TEXT, section TEXT DEFAULT '',
          bbox TEXT NOT NULL, PRIMARY KEY(job_id,id));
        ''')
        c.execute("UPDATE jobs SET status='paused',error='程序已重启，点击继续可从断点恢复' WHERE status IN ('running','queued')")

def paper_row(pid, c=None):
    if c is None:
        with db() as con:
            return paper_row(pid, con)
    row = c.execute('SELECT * FROM papers WHERE id=?', (pid,)).fetchone()
    if row is None:
        from fastapi import HTTPException
        raise HTTPException(404, '文献不存在')
    result = dict(row)
    result['folder_ids'] = [r[0] for r in c.execute('SELECT folder_id FROM paper_folders WHERE paper_id=?', (pid,))]
    result['has_translation'] = (folder(pid) / 'translated.pdf').is_file()
    job = c.execute('SELECT * FROM jobs WHERE paper_id=? ORDER BY created_at DESC LIMIT 1', (pid,)).fetchone()
    result['job'] = dict(job) if job else None
    return result

def sync_meta(pid):
    write_json(folder(pid) / 'metadata.json', paper_row(pid))

class Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_byte))]

def protect(value, decrypt=False):
    if os.name != 'nt':
        raise ValueError('非 Windows 环境请使用 LM_API_KEY 环境变量')
    raw = base64.b64decode(value) if decrypt else value.encode('utf-8')
    buffer = ctypes.create_string_buffer(raw)
    src = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    dest = Blob()
    fn = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dest)):
        raise ValueError('Windows 密钥保护操作失败')
    try:
        out = ctypes.string_at(dest.data, dest.size)
        return out.decode('utf-8') if decrypt else base64.b64encode(out).decode()
    finally:
        ctypes.windll.kernel32.LocalFree(dest.data)

def settings(secret=False):
    path = CONFIG / 'settings.json'
    s = json.loads(path.read_text('utf-8')) if path.exists() else {}
    result = {'api_base': s.get('api_base', os.getenv('LM_API_BASE', '')), 'model': s.get('model', os.getenv('LM_MODEL', '')),
              'timeout': s.get('timeout', 90), 'retries': s.get('retries', 3),
              'glossary': json.loads((CONFIG / 'glossary.json').read_text('utf-8')) if (CONFIG / 'glossary.json').exists() else {},
              'prompt': (CONFIG / 'translation_prompt.txt').read_text('utf-8') if (CONFIG / 'translation_prompt.txt').exists() else 'Translate into Simplified Chinese. Return only translation.'}
    key = os.getenv('LM_API_KEY', '')
    if s.get('key_blob'):
        try:
            key = protect(s['key_blob'], True)
        except ValueError:
            key = ''
    result['has_key'] = bool(key)
    if secret:
        result['api_key'] = key
    return result

"""Consistent backup and validated restore. Secrets and project dependencies are excluded."""
import json
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath
from .core import CONFIG, DATA, LOCK, db, now, settings

def backup():
    with LOCK:
        stamp = now().replace(':','').replace('.','').replace('+','')
        target = DATA/'backups'/f'LiteratureManager-{stamp}.zip'
        with tempfile.TemporaryDirectory(dir=DATA/'cache') as temp:
            snapshot = Path(temp)/'library.db'
            with closing(sqlite3.connect(DATA/'library.db')) as source, closing(sqlite3.connect(snapshot)) as dest:
                source.backup(dest)
            with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
                z.write(snapshot,'data/library.db')
                for p in (DATA/'library').rglob('*'):
                    if p.is_file():
                        z.write(p,'data/'+p.relative_to(DATA).as_posix())
                # Application caches are flat JSON files. Never package dependency caches or staging areas.
                for p in (DATA/'cache').glob('*.json'):
                    z.write(p,'data/'+p.relative_to(DATA).as_posix())
                s = settings()
                s.pop('has_key',None)
                z.writestr('manifest.json',json.dumps({'version':1,'created_at':now()}))
                z.writestr('config/public-settings.json',json.dumps(s,ensure_ascii=False))
        return target

def restore(archive):
    with LOCK:
        with db() as c:
            if c.execute("SELECT 1 FROM jobs WHERE status IN ('running','queued')").fetchone():
                raise ValueError('请先暂停所有翻译任务，并等待当前 API 请求结束')
        from .translation import THREADS, THREAD_LOCK
        with THREAD_LOCK:
            if THREADS:
                raise ValueError('翻译请求正在收尾，请稍后恢复')
        with tempfile.TemporaryDirectory(dir=DATA/'cache') as temp:
            stage = Path(temp)
            with zipfile.ZipFile(archive) as z:
                if sum(i.file_size for i in z.infolist()) > 20*1024**3:
                    raise ValueError('备份展开后超过 20GB 限制')
                for info in z.infolist():
                    name = info.filename
                    parts = PurePosixPath(name).parts
                    if '\\' in name or ':' in name or name.startswith('/') or '..' in parts or (info.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ValueError('备份包含不安全的路径')
                    allowed = name in ('manifest.json','data/library.db','config/public-settings.json') or name.startswith(('data/library/','data/cache/'))
                    if not allowed:
                        raise ValueError('备份包含未知文件')
                if json.loads(z.read('manifest.json'))['version'] != 1:
                    raise ValueError('备份版本不支持')
                z.extractall(stage)
            source = stage/'data/library.db'
            with closing(sqlite3.connect(source)) as c:
                if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('备份数据库损坏')
                for table in ['papers','folders','paper_folders','jobs','chunks']:
                    c.execute(f'SELECT * FROM {table} LIMIT 1')
                for pid, pages in c.execute('SELECT id,pages FROM papers'):
                    from .core import folder
                    folder(pid)
                    if pages > 0 and not (stage/'data/library'/pid/'original.pdf').is_file():
                        raise ValueError('备份缺少原始文献')
                for jid, options in c.execute("SELECT id,options FROM jobs WHERE status IN ('queued','running')").fetchall():
                    state='failed' if json.loads(options).get('engine')=='pdf2zh' else 'paused'
                    c.execute('UPDATE jobs SET status=? WHERE id=?',(state,jid))
                c.commit()
            # Always create an undo snapshot before replacement; all API writes share LOCK.
            previous = backup()
            with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(DATA/'library.db')) as dest:
                src.backup(dest)
            # Older backups predate per-view reading positions. Add only the
            # compatible table; do not run task recovery against live threads.
            with db() as c:
                c.execute('CREATE TABLE IF NOT EXISTS reading_states(paper_id TEXT REFERENCES papers(id) ON DELETE CASCADE, view_key TEXT NOT NULL, state TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(paper_id,view_key))')
            for name in ['library']:
                target = DATA/name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(stage/'data'/name,target,dirs_exist_ok=True) if (stage/'data'/name).exists() else target.mkdir()
            # Keep pip cache; replace only app JSON caches to avoid stale extraction IDs.
            for p in (DATA/'cache').glob('*.json'):
                p.unlink()
            cached = stage/'data/cache'
            if cached.exists():
                shutil.copytree(cached,DATA/'cache',dirs_exist_ok=True)
            public = stage/'config/public-settings.json'
            if public.exists():
                from .core import write_json, atomic_text
                s = json.loads(public.read_text('utf-8'))
                write_json(CONFIG/'glossary.json',s.get('glossary',{}))
                atomic_text(CONFIG/'translation_prompt.txt',s.get('prompt',''))
                existing = CONFIG/'settings.json'
                old = json.loads(existing.read_text('utf-8')) if existing.exists() else {}
                for k in ['api_base','model','timeout','retries','ollama_host','ollama_model','ollama_timeout','pdf2zh_python','pdf2zh_cache','pdf2zh_assets']:
                    if k in s:
                        old[k]=s[k]
                write_json(existing,old)
            return previous

if __name__ == '__main__':
    import argparse
    from .core import init
    p = argparse.ArgumentParser()
    p.add_argument('action',choices=['backup','restore'])
    p.add_argument('archive',nargs='?')
    p.add_argument('--confirm',action='store_true')
    args = p.parse_args()
    # CLI only while server is stopped (use HTTP backup when running).
    init()
    if args.action == 'backup':
        print(backup())
    elif args.confirm and args.archive:
        print('恢复完成；恢复前快照：',restore(Path(args.archive)))
    else:
        p.error('恢复必须提供 archive 和 --confirm；操作前请停止系统')

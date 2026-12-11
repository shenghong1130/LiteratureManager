"""Prepare a reviewed PUBLIC Git snapshot without changing the personal library.

Only files whose input hashes were explicitly reviewed are exported. The live
database is read through SQLite.backup(), never edited or copied without WAL.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
POLICY = 'config/public_library.json'
MANIFEST = 'data/publication.json'
TABLES = ('folders', 'papers', 'paper_folders', 'jobs', 'chunks',
          'reading_states', 'zotero_mappings')
SECRET = re.compile(
    r'(?i)(?:\bsk-(?:proj-|ant-)?[a-z0-9_-]{24,}|'
    r'\bgh[pousr]_[a-z0-9]{30,}|\bgithub_pat_[a-z0-9_]{30,}|'
    r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|'
    r'(?:api[_-]?key|access[_-]?token|password|key_blob)["\x27]?\s*[:=]\s*'
    r'["\x27]?(?!null\b|false\b|true\b)[a-z0-9_+/=-]{12,})')
LOCAL_KEYS = {'source_root', 'source_path', 'resolved_path', 'pdf2zh_python',
              'pdf2zh_cache', 'pdf2zh_assets'}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def git(*args, data=None):
    return subprocess.check_output(['git', *args], cwd=ROOT, input=data)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def check_secret(value, label):
    if SECRET.search(value):
        raise ValueError(f'Possible credential in {label}; review locally (value withheld)')


def clean(value):
    if isinstance(value, dict):
        result = {k: clean(v) for k, v in value.items() if k not in LOCAL_KEYS}
        # The application stores a nested task options object as JSON text.
        if isinstance(result.get('options'), str):
            result['options'] = json.dumps(clean(json.loads(result['options'])), ensure_ascii=False)
        return result
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def clean_record(row):
    result = dict(row)
    for key, value in result.items():
        if isinstance(value, str):
            if key in ('options', 'managed', 'state'):
                value = json.dumps(clean(json.loads(value)), ensure_ascii=False)
                result[key] = value
            check_secret(value, f'database column {key}')
    return result


def make_database(source, destination, allowed):
    """Rebuild from schema/selected rows; no deleted private text in freelists."""
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as live:
        with closing(sqlite3.connect(':memory:')) as snapshot:
            live.backup(snapshot)
            snapshot.row_factory = sqlite3.Row
            if snapshot.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Source database integrity check failed')
            if snapshot.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Source database has broken relationships')
            jobs = {r['id'] for r in snapshot.execute('SELECT * FROM jobs')
                    if r['paper_id'] in allowed and r['status'] not in ('running', 'queued')}
            if snapshot.execute("SELECT count(*) FROM jobs WHERE status IN ('running','queued')").fetchone()[0]:
                raise ValueError('Wait for active translations before publishing')
            # Retain only folders used by public papers, plus their ancestors.
            folder_rows = {r['id']: r for r in snapshot.execute('SELECT * FROM folders')}
            folders = {r['folder_id'] for r in snapshot.execute('SELECT * FROM paper_folders')
                       if r['paper_id'] in allowed}
            pending = list(folders)
            while pending:
                parent = folder_rows[pending.pop()]['parent_id']
                if parent and parent not in folders:
                    folders.add(parent)
                    pending.append(parent)
            with closing(sqlite3.connect(destination)) as out:
                for name in TABLES:
                    schema = snapshot.execute('SELECT sql FROM sqlite_master WHERE type=? AND name=?',
                                              ('table', name)).fetchone()
                    if not schema:
                        continue
                    out.execute(schema[0])
                    for row in snapshot.execute(f'SELECT * FROM "{name}" ORDER BY rowid'):
                        keep = (row['id'] in folders if name == 'folders' else
                                row['id'] in allowed if name == 'papers' else
                                row['id'] in jobs if name == 'jobs' else
                                row['job_id'] in jobs if name == 'chunks' else
                                row['target_id'] in (allowed if row['kind'] == 'paper' else folders)
                                if name == 'zotero_mappings' else row['paper_id'] in allowed)
                        if keep:
                            values = clean_record(row)
                            out.execute(f'INSERT INTO "{name}" VALUES ({",".join("?" for _ in values)})',
                                        tuple(values.values()))
                for index, in snapshot.execute("SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):
                    out.execute(index)
                out.commit()
                if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or out.execute('PRAGMA foreign_key_check').fetchall():
                    raise ValueError('Public database validation failed')
                out.execute('VACUUM')


def prepare(source_root, output, policy):
    allowed = set(policy['papers'])
    output.mkdir(parents=True, exist_ok=False)
    for pid, grant in policy['papers'].items():
        if not re.fullmatch('[0-9a-f]{32}', pid):
            raise ValueError('Invalid paper ID')
        original = source_root / 'data/library' / pid / 'original.pdf'
        if digest(original.read_bytes()) != grant['original_sha256']:
            raise ValueError(f'Original edition changed: {pid}; recheck rights')
        for relative, expected in grant['reviewed_files'].items():
            path = Path(relative)
            if path.is_absolute() or '..' in path.parts or '\\' in relative or ':' in relative:
                raise ValueError('Invalid relative publication path')
            source = original.parent / path
            value = source.read_bytes()
            if digest(value) != expected:
                raise ValueError(f'Unreviewed change: {pid}/{relative}')
            if source.suffix in ('.json', '.md', '.txt', '.svg'):
                check_secret(value.decode('utf-8'), f'{pid}/{relative}')
                if source.suffix == '.json':
                    parsed = json.loads(value)
                    public = clean(parsed)
                    if public != parsed:
                        value = encoded(public)
            if len(value) >= 100 * 1024 * 1024:
                raise ValueError('File exceeds GitHub regular Git limit')
            target = output / 'data/library' / pid / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(value)
    make_database(source_root / 'data/library.db', output / 'data/library.db', allowed)
    files = {p.relative_to(output).as_posix(): digest(p.read_bytes())
             for p in sorted((output / 'data').rglob('*')) if p.is_file()}
    (output / MANIFEST).write_bytes(encoded({'format': 1, 'papers': sorted(allowed), 'files': files}))
    return files


def verify(read, paths):
    """Validate staged/committed bytes, rather than the different live database."""
    manifest = json.loads(read(MANIFEST))
    policy = json.loads(read(POLICY))
    if set(manifest['papers']) != set(policy['papers']):
        raise ValueError('Manifest and reviewed paper allowlist differ')
    expected = set(manifest['files']) | {MANIFEST, 'data/.gitkeep'}
    actual = {p for p in paths if p.startswith('data/')}
    if actual - expected or set(manifest['files']) - actual:
        raise ValueError('Unreviewed/missing data paths in Git')
    for path, sha in manifest['files'].items():
        if digest(read(path)) != sha:
            raise ValueError(f'Unreviewed public data: {path}. Run publication export; do not git add the live database.')
    with tempfile.TemporaryDirectory(prefix='lm-public-check-') as temp:
        db = Path(temp) / 'library.db'
        db.write_bytes(read('data/library.db'))
        with closing(sqlite3.connect(db)) as c:
            if {r[0] for r in c.execute('SELECT id FROM papers')} != set(policy['papers']):
                raise ValueError('Public database includes unapproved papers')
            if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Invalid public database')
    print(f'Public snapshot verified: {len(policy["papers"])} papers, {len(manifest["files"])} data files')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--stage', action='store_true', help='Stage reviewed public snapshot; preserve all live files')
    group.add_argument('--verify-index', action='store_true')
    group.add_argument('--verify-head', action='store_true')
    args = parser.parse_args()
    if args.stage:
        policy = json.loads((ROOT / POLICY).read_text('utf-8'))
        (ROOT / 'tmp').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='public-', dir=ROOT / 'tmp') as temp:
            output = Path(temp) / 'export'
            files = prepare(ROOT, output, policy)
            # Remove obsolete PUBLIC entries from the index only. The personal
            # library is never deleted when its approved publication set shrinks.
            previous = json.loads(git('show', 'HEAD:' + MANIFEST))
            for path in set(previous['files']) - set(files):
                git('update-index', '--force-remove', '--', path)
            for path in [*files, MANIFEST]:
                oid = git('hash-object', '-w', '--stdin', data=(output / path).read_bytes()).decode().strip()
                git('update-index', '--add', '--cacheinfo', f'100644,{oid},{path}')
            (ROOT / MANIFEST).write_bytes((output / MANIFEST).read_bytes())
        print('Public data staged. Live database and attachments were NOT replaced.')
    ref = 'HEAD:' if args.verify_head else ':'
    listing = git('ls-tree', '-r', '--name-only', '-z', 'HEAD') if args.verify_head else git('ls-files', '-z')
    verify(lambda path: git('show', ref + path), set(listing.decode('utf-8').rstrip('\0').split('\0')))


if __name__ == '__main__':
    main()

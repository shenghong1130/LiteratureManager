"""Public snapshot isolation, WAL consistency and accidental staging protection."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from scripts.publish_library import digest, prepare, verify, encoded, POLICY, MANIFEST


def test_public_snapshot_filters_wal_and_preserves_local_files(tmp_path):
    source = tmp_path / '个人文献'
    (source / 'data').mkdir(parents=True)
    approved, private = 'a' * 32, 'b' * 32
    with closing(sqlite3.connect(source / 'data/library.db')) as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE folders(id TEXT PRIMARY KEY,name TEXT,parent_id TEXT REFERENCES folders(id));
        CREATE TABLE papers(id TEXT PRIMARY KEY,title TEXT);
        CREATE TABLE paper_folders(paper_id TEXT REFERENCES papers(id),folder_id TEXT REFERENCES folders(id));
        CREATE TABLE jobs(id TEXT PRIMARY KEY,paper_id TEXT REFERENCES papers(id),status TEXT,options TEXT);
        CREATE TABLE chunks(job_id TEXT REFERENCES jobs(id),source TEXT);
        CREATE TABLE reading_states(paper_id TEXT REFERENCES papers(id),state TEXT);
        ''')
        c.executemany('INSERT INTO papers VALUES (?,?)', [(approved, 'public'), (private, 'private')])
        c.executemany('INSERT INTO folders VALUES (?,?,?)', [('root', 'parent', None), ('child', 'child', 'root'), ('private', 'private', None)])
        c.executemany('INSERT INTO paper_folders VALUES (?,?)', [(approved, 'child'), (private, 'private')])
        c.executemany('INSERT INTO jobs VALUES (?,?,?,?)', [('j1', approved, 'completed', json.dumps({'pdf2zh_python': 'D:/private/venv', 'model': 'local'})), ('j2', private, 'completed', '{}')])
        c.executemany('INSERT INTO chunks VALUES (?,?)', [('j1', 'allowed content'), ('j2', 'EXCLUDED_COPYRIGHT_TEXT')])
        c.execute('INSERT INTO reading_states VALUES (?,?)', (approved, '{"page":2}'))
        c.commit()  # Leave WAL connection open: export must include committed rows.
        folder = source / 'data/library' / approved
        folder.mkdir(parents=True)
        (folder / 'original.pdf').write_bytes(b'self-authored fixture bytes')
        (folder / 'notes.md').write_bytes(b'reviewed note\r\n')
        (folder / 'metadata.json').write_bytes(encoded({'source_root': 'D:/personal', 'title': 'public'}))
        (folder / 'figures').mkdir()
        (folder / 'figures/comparison.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')
        hashes = {f.relative_to(folder).as_posix(): digest(f.read_bytes()) for f in folder.rglob('*') if f.is_file()}
        policy = {'papers': {approved: {'original_sha256': hashes['original.pdf'], 'reviewed_files': hashes}}}
        output = tmp_path / 'export'
        prepare(source, output, policy)
        assert {f.relative_to(folder).as_posix(): digest(f.read_bytes()) for f in folder.rglob('*') if f.is_file()} == hashes
        assert (output / 'data/library' / approved / 'figures/comparison.svg').read_bytes() == (folder / 'figures/comparison.svg').read_bytes()
        assert c.execute('SELECT count(*) FROM papers').fetchone()[0] == 2
        assert b'EXCLUDED_COPYRIGHT_TEXT' not in (output / 'data/library.db').read_bytes()
        with closing(sqlite3.connect(output / 'data/library.db')) as public:
            assert public.execute('SELECT id FROM papers').fetchall() == [(approved,)]
            assert public.execute('SELECT count(*) FROM folders').fetchone()[0] == 2
            assert json.loads(public.execute('SELECT state FROM reading_states').fetchone()[0]) == {'page': 2}
            assert json.loads(public.execute('SELECT options FROM jobs').fetchone()[0]) == {'model': 'local'}
        assert 'source_root' not in json.loads((output / 'data/library' / approved / 'metadata.json').read_bytes())
        (output / POLICY).parent.mkdir(exist_ok=True)
        (output / POLICY).write_bytes(encoded(policy))
        paths = {p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_file()}
        verify(lambda name: (output / name).read_bytes(), paths)
        # git add of the full personal database must fail before public push.
        with closing(sqlite3.connect(output / 'data/library.db')) as public:
            public.execute('INSERT INTO papers VALUES (?,?)', (private, 'private'))
            public.commit()
        with pytest.raises(ValueError, match='Unreviewed public data'):
            verify(lambda name: (output / name).read_bytes(), paths)
        (folder / 'notes.md').write_text('new unreviewed private note', encoding='utf-8')
        with pytest.raises(ValueError, match='Unreviewed change'):
            prepare(source, tmp_path / 'refused', policy)
        # Even a newly approved hash cannot bypass credential scanning.
        (folder / 'notes.md').write_text('api_key="sk-' + 'x' * 40 + '"', encoding='utf-8')
        policy['papers'][approved]['reviewed_files']['notes.md'] = digest((folder / 'notes.md').read_bytes())
        with pytest.raises(ValueError, match='Possible credential'):
            prepare(source, tmp_path / 'secret-refused', policy)
        (folder / 'notes.md').write_text('reviewed note', encoding='utf-8')
        (folder / 'figures/comparison.svg').write_text('<svg>api_key="sk-' + 'x' * 40 + '"</svg>', encoding='utf-8')
        for name in ('notes.md', 'figures/comparison.svg'):
            policy['papers'][approved]['reviewed_files'][name] = digest((folder / name).read_bytes())
        with pytest.raises(ValueError, match='Possible credential'):
            prepare(source, tmp_path / 'svg-secret-refused', policy)

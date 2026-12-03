"""Synthetic Zotero fixtures only; never read or write the user's Zotero library."""
import json
import sqlite3
import uuid

import pymupdf as fitz
from app.backend.backup import backup, restore
from app.backend.core import DATA, db, folder, paper_row
from scripts import migrate_zotero as m
from tests.fixtures import create_paper


def zotero_fixture(root):
    root.mkdir()
    c = sqlite3.connect(root/'zotero.sqlite')
    c.executescript('''
    CREATE TABLE items(itemID INTEGER PRIMARY KEY,itemTypeID INTEGER,libraryID INTEGER,key TEXT);
    CREATE TABLE itemTypes(itemTypeID INTEGER,typeName TEXT);
    CREATE TABLE fields(fieldID INTEGER,fieldName TEXT);
    CREATE TABLE itemDataValues(valueID INTEGER PRIMARY KEY,value TEXT);
    CREATE TABLE itemData(itemID INTEGER,fieldID INTEGER,valueID INTEGER);
    CREATE TABLE creators(creatorID INTEGER,firstName TEXT,lastName TEXT,fieldMode INTEGER);
    CREATE TABLE creatorTypes(creatorTypeID INTEGER,creatorType TEXT);
    CREATE TABLE itemCreators(itemID INTEGER,creatorID INTEGER,creatorTypeID INTEGER,orderIndex INTEGER);
    CREATE TABLE collections(collectionID INTEGER,collectionName TEXT,parentCollectionID INTEGER,libraryID INTEGER,key TEXT);
    CREATE TABLE collectionItems(collectionID INTEGER,itemID INTEGER);
    CREATE TABLE itemAttachments(itemID INTEGER,parentItemID INTEGER,linkMode INTEGER,contentType TEXT,path TEXT);
    CREATE TABLE itemNotes(itemID INTEGER,parentItemID INTEGER,note TEXT,title TEXT);
    CREATE TABLE itemAnnotations(itemID INTEGER,parentItemID INTEGER,text TEXT,comment TEXT,pageLabel TEXT);
    CREATE TABLE tags(tagID INTEGER,name TEXT);
    CREATE TABLE itemTags(itemID INTEGER,tagID INTEGER,type INTEGER);
    CREATE TABLE deletedItems(itemID INTEGER);
    ''')
    c.executemany('INSERT INTO itemTypes VALUES(?,?)',[(1,'journalArticle'),(2,'attachment'),(3,'note'),(4,'annotation')])
    c.executemany('INSERT INTO fields VALUES(?,?)',enumerate(['title','DOI','date','publicationTitle','url','abstractNote'],1))
    c.executemany('INSERT INTO items VALUES(?,?,1,?)',[(1,1,'PAPER001'),(2,1,'NOPDF001'),(3,1,'DUPLI001'),(10,2,'PDF00001'),(11,2,'OTHER001'),(12,2,'CHINA001'),(13,2,'TEXT0001'),(14,2,'MISSING1'),(15,2,'DUPPDF01'),(20,3,'NOTE0001'),(21,3,'NOTE0002'),(22,3,'NOTE0003'),(30,4,'ANNOT001'),(99,1,'DELETED1')])
    doi='10.12345/zotero.'+uuid.uuid4().hex
    for iid, values in [(1,['真实测试论文',doi,'2024-01-02','测试期刊','https://example.org/paper','完整中文摘要']), (2,['暂无附件的真实条目',doi+'.missing','2025']), (3,['相同 DOI 的另一条 Zotero 记录',doi,'2024'])]:
        for fid,value in enumerate(values,1):
            vid=c.execute('INSERT INTO itemDataValues(value) VALUES(?)',(value,)).lastrowid
            c.execute('INSERT INTO itemData VALUES(?,?,?)',(iid,fid,vid))
    c.execute('INSERT INTO deletedItems VALUES(99)')
    c.execute("INSERT INTO creators VALUES(1,'Ada','Lovelace',0)")
    c.execute("INSERT INTO creatorTypes VALUES(1,'author')")
    c.execute('INSERT INTO itemCreators VALUES(1,1,1,0)')
    c.executemany('INSERT INTO collections VALUES(?,?,?,1,?)',[(1,'研究目录',None,'FOLDER01'),(2,'子目录',1,'FOLDER02')])
    c.executemany('INSERT INTO collectionItems VALUES(?,?)',[(1,1),(2,1),(2,2),(1,3)])
    c.executemany('INSERT INTO itemAttachments VALUES(?,?,0,?,?)',[(10,1,'application/pdf','storage:原始.pdf'),(11,1,'application/pdf','storage:未知版本.pdf'),(12,1,'application/pdf','storage:译文.pdf'),(13,1,'text/plain','storage:附加信息.txt'),(14,2,'application/pdf','storage:待补齐.pdf'),(15,3,'application/pdf','storage:另一版本.pdf')])
    for iid,parent in [(20,1),(21,2),(22,3)]:
        c.execute('INSERT INTO itemNotes VALUES(?,?,?,?)',(iid,parent,'<h1>阅读笔记</h1><p>保留 <strong>原始内容</strong> &amp; 中文。</p>','阅读笔记'))
    c.execute("INSERT INTO itemAnnotations VALUES(30,10,'引用原文','批注内容','2')")
    c.execute("INSERT INTO tags VALUES(1,'FPGA')")
    c.execute('INSERT INTO itemTags VALUES(1,1,0)')
    c.commit();c.close()
    original=create_paper(root/'storage/PDF00001/原始.pdf',doi=doi)
    create_paper(root/'storage/OTHER001/未知版本.pdf',title='Ambiguous extra attachment',doi=doi+'.other')
    create_paper(root/'storage/DUPPDF01/另一版本.pdf',title='Same DOI, different file',doi=doi)
    chinese=root/'storage/CHINA001/译文.pdf';chinese.parent.mkdir(parents=True)
    with fitz.open() as d:
        p=d.new_page();p.insert_text((40,50),'中文译文技术术语公式与引用完整保留。'*8,fontname='china-s');d.save(chinese)
    extra=root/'storage/TEXT0001/附加信息.txt';extra.parent.mkdir(parents=True);extra.write_text('原始独立附件','utf-8')
    return original


def test_migration_idempotence_incremental_and_backup(client,tmp_path):
    root=tmp_path/'中文 Zotero 数据';original=zotero_fixture(root)
    source_db=m.sha256(root/'zotero.sqlite');source_pdf=m.sha256(original)
    before=m.target_state();database_hash=m.sha256(DATA/'library.db')
    source=m.read_source(root);plan=m.plan_migration(source)
    assert m.sha256(DATA/'library.db')==database_hash  # dry-run makes no target writes
    assert plan['stats']['source_papers']==3 and plan['stats']['new_papers']==2
    assert plan['stats']['missing_attachments']==1 and plan['stats']['new_folders']==2
    assert plan['stats']['confirmed_chinese_pdfs']==1
    result=m.apply_migration(plan)
    assert result['new_papers']==2
    assert m.sha256(root/'zotero.sqlite')==source_db and m.sha256(original)==source_pdf
    verification=m.verify_migration(source)
    assert verification['verified_unique_pdf_files']==4
    assert verification['verified_notes']==3
    state=m.target_state();first=source['items'][0];second=source['items'][1]
    pid=state['mappings'][m.mapping_key(source,first)]['target_id']
    absent=state['mappings'][m.mapping_key(source,second)]['target_id']
    assert len(state['papers'])==len(before['papers'])+2
    assert state['mappings'][m.mapping_key(source,source['items'][2])]['target_id']==pid
    paper=paper_row(pid)
    assert paper['authors']=='Ada Lovelace' and paper['year']=='2024'
    assert len(paper['folder_ids'])==2 and paper['has_translation']
    assert m.sha256(folder(pid)/'original.pdf')==source_pdf
    archived=json.loads(m.archive_path(pid,source,first).read_text('utf-8'))
    assert archived['source_item']['fields']['abstractNote']=='完整中文摘要'
    assert archived['source_item']['notes'][0]['note'].startswith('<h1>')
    assert any(a['role']=='preserved_attachment' and a['is_pdf'] for a in archived['copied_attachments'])
    assert '批注内容' in (folder(pid)/'notes.md').read_text('utf-8')
    assert not (folder(absent)/'original.pdf').exists()
    assert client.post(f'/api/papers/{absent}/jobs',json={}).status_code==400
    assert client.put(f'/api/papers/{absent}/progress',json={'page':1}).status_code==400
    after=m.plan_migration(source)['stats']
    assert after['new_papers']==after['new_folders']==after['updated_items']==0
    assert m.apply_migration(m.plan_migration(source))['unchanged_items']==3

    # Preserve manual metadata, notes and folder edits over repeated source changes.
    client.patch('/api/papers/'+pid,json={'title':'我的本地标题'})
    note_path=folder(pid)/'notes.md'
    note_path.write_text('手写前言\n'+note_path.read_text('utf-8').replace('原始内容','本地修改内容'),'utf-8')
    fid=state['mappings'][m.mapping_key(source,source['collections'][0],'folder')]['target_id']
    client.patch('/api/folders/'+fid,json={'name':'我的本地分类'})
    with sqlite3.connect(root/'zotero.sqlite') as c:
        c.execute("UPDATE itemNotes SET note='<p>源端更新后的笔记</p>' WHERE itemID=20")
        c.execute("UPDATE collections SET collectionName='源端重命名' WHERE collectionID=1")
    updated=m.read_source(root)
    applied=m.apply_migration(m.plan_migration(updated))
    assert applied['conflicts_preserved']
    m.apply_migration(m.plan_migration(updated))
    assert paper_row(pid)['title']=='我的本地标题'
    assert '手写前言' in note_path.read_text('utf-8') and '本地修改内容' in note_path.read_text('utf-8')
    assert m.target_state()['folders'][fid]['name']=='我的本地分类'
    assert '源端更新后的笔记' in m.archive_path(pid,updated,updated['items'][0]).read_text('utf-8')
    assert m.verify_migration(updated)['verified_items']==3

    # Backups include extension files and metadata-only entries, and restore mappings.
    archive=backup()
    extra_path=next(folder(pid).glob('attachments/*.txt'));extra_bytes=extra_path.read_bytes()
    extra_path.unlink()
    restore(archive)
    assert extra_path.read_bytes()==extra_bytes
    assert m.verify_migration(updated)['verified_items']==3
    assert paper_row(absent)['pages']==0

    # Missing PDF becomes available: fill the same stable ID without another record.
    create_paper(root/'storage/MISSING1/待补齐.pdf',title='Now available',doi=paper_row(absent)['doi'])
    updated=m.read_source(root)
    assert m.plan_migration(updated)['stats']['new_papers']==0
    m.apply_migration(m.plan_migration(updated))
    assert paper_row(absent)['pages']==2 and (folder(absent)/'original.pdf').is_file()
    assert m.verify_migration(updated)['verified_unique_pdf_files']==5
    assert m.plan_migration(updated)['stats']['updated_items']==0


def test_readonly_wal_snapshot_and_safe_paths(tmp_path):
    root=tmp_path/'只读快照';root.mkdir();path=root/'zotero.sqlite'
    with sqlite3.connect(path) as writer:
        writer.execute('PRAGMA journal_mode=WAL')
        writer.execute('CREATE TABLE example(value TEXT)');writer.commit()
        writer.execute("INSERT INTO example VALUES('已提交的 WAL 数据')");writer.commit()
        original=m.sha256(path)
        with m.source_snapshot(path) as reader:
            assert reader.execute('SELECT value FROM example').fetchone()[0]=='已提交的 WAL 数据'
            import pytest
            with pytest.raises(sqlite3.OperationalError):reader.execute('DELETE FROM example')
        assert m.sha256(path)==original
    assert m.attachment_path(root,{'key':'SAFEKEY1','path':'storage:../../escape.pdf'}) is None
    assert m.attachment_path(root,{'key':'../bad','path':'storage:a.pdf'}) is None
    assert m.attachment_path(root,{'key':'SAFEKEY1','path':'attachments:a.pdf'}) is None
    assert m.attachment_path(root,{'key':'SAFEKEY1','path':'https://example.org/p.pdf'}) is None


def test_interrupted_metadata_only_without_doi(client,tmp_path):
    root=tmp_path/'无 DOI 中断恢复';zotero_fixture(root)
    with sqlite3.connect(root/'zotero.sqlite') as c:
        c.execute('DELETE FROM itemData WHERE itemID=2 AND fieldID=2')
    source=m.read_source(root)
    item=next(i for i in source['items'] if i['itemID']==2)
    # Emulate interruption immediately after the actual row insert.
    pid=m.make_metadata_only(source,item,m.paper_metadata(item))
    plan=m.plan_migration(source)
    entry=next(e for e in plan['items'] if e['item']['itemID']==2)
    assert entry['target_id']==pid
    m.apply_migration(plan)
    state=m.target_state()
    assert state['mappings'][m.mapping_key(source,item)]['target_id']==pid
    assert m.verify_migration(source)['verified_items']==3
    assert m.plan_migration(source)['stats']['new_papers']==0

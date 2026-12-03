import io,json,zipfile,hashlib,sqlite3
from contextlib import closing
from app.backend.core import DATA,db,init
from tests.fixtures import create_paper
from tests.test_system import upload


def test_reading_views_persist_and_restore(client,tmp_path):
    pdf=create_paper(tmp_path/'阅读进度.pdf',doi='10.12345/reading.position')
    pid=upload(client,pdf)['id'];digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
    client.patch(f'/api/papers/{pid}',json={'keywords':'reading position regression'})
    state={'page':3,'offset':.43,'zoom':1.35,'fit':'custom'}
    # Translated PDFs can have more pages than the two-page original.
    assert client.put(f'/api/papers/{pid}/reading-state/chinese-llm',json=state).status_code==200
    assert client.put(f'/api/papers/{pid}/reading-state/original',json={**state,'page':2,'fit':'page'}).status_code==200
    assert client.put(f'/api/papers/{pid}/progress',json={'page':2}).status_code==200
    assert client.put(f'/api/papers/{pid}/reading-state/workspace',json={'tab':'bilingual','edition':'llm','collapsed':True}).status_code==200
    assert client.put(f'/api/papers/{pid}/reading-state/original',json={**state,'offset':2}).status_code==422
    assert client.put(f'/api/papers/{pid}/reading-state/original',json={**state,'zoom':100}).status_code==422
    init();saved=client.get(f'/api/papers/{pid}/reading-state').json()
    assert saved['chinese-llm']['page']==3 and saved['chinese-llm']['offset']==.43
    assert saved['original']['page']==2 and saved['workspace']['collapsed'] is True
    snapshot=client.post('/api/backups').json();archive=client.get(snapshot['url']).content
    client.put(f'/api/papers/{pid}/reading-state/original',json={'page':1})
    response=client.post('/api/restore',files={'file':('reading.zip',archive)},data={'confirm':'RESTORE'})
    assert response.status_code==200,response.text
    assert client.get(f'/api/papers/{pid}/reading-state').json()==saved
    original=client.get(f'/api/papers/{pid}/files/original.pdf').content
    assert hashlib.sha256(original).hexdigest()==digest
    # Old backups without this optional table remain usable immediately after restore.
    old=tmp_path/'old.db';old.write_bytes(zipfile.ZipFile(io.BytesIO(archive)).read('data/library.db'))
    with closing(sqlite3.connect(old)) as c:
        c.execute('PRAGMA journal_mode=DELETE');c.execute('DROP TABLE reading_states');c.commit()
    result=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as src,zipfile.ZipFile(result,'w') as dest:
        for item in src.infolist():dest.writestr(item,old.read_bytes() if item.filename=='data/library.db' else src.read(item.filename))
    assert client.post('/api/restore',files={'file':('old.zip',result.getvalue())},data={'confirm':'RESTORE'}).status_code==200
    assert client.get(f'/api/papers/{pid}/reading-state').json()=={}
    assert client.get(f'/api/papers/{pid}').json()['page']==2
    assert client.delete(f'/api/papers/{pid}?confirm={pid}').status_code==200

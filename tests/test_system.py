import hashlib
import io
import json
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pymupdf as fitz
from app.backend import translation
from app.backend.core import CONFIG, DATA, ROOT, db, folder, init, settings, protect, write_json
from app.backend.pdf_service import extract, generate_pdf
from tests.fixtures import create_paper

def upload(c,path,fid=None):
    with path.open('rb') as f:
        return c.post('/api/papers/import',files=[('files',(path.name,f,'application/pdf'))],data={'folder_id':fid} if fid else {}).json()[0]

def wait_job(c,jid,states=('completed','failed'),timeout=180):
    end=time.time()+timeout
    while time.time()<end:
        r=c.get('/api/jobs/'+jid).json()
        if r['status'] in states:return r
        time.sleep(.05)
    raise AssertionError(r)

def test_library_and_backup(client,tmp_path):
    c=client
    a=c.post('/api/folders',json={'name':'研究方向'}).json()['id']
    b=c.post('/api/folders',json={'name':'双语研究','parent_id':a}).json()['id']
    assert c.patch('/api/folders/'+a,json={'name':'无效循环','parent_id':b}).status_code==400
    assert c.patch('/api/folders/'+b,json={'name':'论文阅读','parent_id':a}).status_code==200
    pdf=create_paper(tmp_path/'中文路径'/'测试论文.pdf')
    source_hash=hashlib.sha256(pdf.read_bytes()).hexdigest()
    result=upload(c,pdf,b);assert result['status']=='imported';pid=result['id']
    assert upload(c,pdf,a)['status']=='duplicate'
    alternate=create_paper(tmp_path/'不同文件相同DOI.pdf',title='Different file, same DOI')
    assert upload(c,alternate)['status']=='duplicate'
    p=c.get('/api/papers/'+pid).json()
    assert set(p['folder_ids'])=={a,b} and p['authors']=='Lin Chen; Mei Wang' and p['year']=='2026'
    assert len(c.get('/api/papers?q=neural').json())==1
    assert c.patch('/api/papers/'+pid,json={'folder_ids':[a],'favorite':True,'title':'中文标题'}).status_code==200
    assert c.get('/api/papers?view=favorites').json()[0]['id']==pid
    assert c.put('/api/papers/'+pid+'/progress',json={'page':2}).status_code==200
    assert c.put('/api/papers/'+pid+'/progress',json={'page':3}).status_code==400
    for kind in ['notes','summary']:
        assert c.put(f'/api/papers/{pid}/documents/{kind}',json={'content':'## 中文研究笔记\n已保存 **Markdown**'}).status_code==200
    parsed=c.get(f'/api/papers/{pid}/extraction').json()
    assert parsed['pages'][0]['two_columns']
    chunks=parsed['pages'][0]['chunks']
    text=' '.join(x['source'] for x in chunks)
    assert text.index('1 Introduction') < text.index('Each paragraph') < text.index('2 Methods')
    with pdf.open('rb') as f: assert c.post(f'/api/papers/{pid}/chinese',files={'file':('已授权中文.pdf',f,'application/pdf')}).status_code==200
    assert c.get('/api/papers/'+pid).json()['translated_source']=='imported'
    assert c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True}).status_code==400 # no configured key
    backup=c.post('/api/backups').json()
    archive=DATA/'backups'/backup['name']
    with zipfile.ZipFile(archive) as z:
        assert 'data/library.db' in z.namelist()
        assert not any('settings.json'==x for x in z.namelist())
    c.patch('/api/papers/'+pid,json={'title':'备份后改动'})
    with archive.open('rb') as f: result=c.post('/api/restore',files={'file':('backup.zip',f)},data={'confirm':'RESTORE'})
    assert result.status_code==200,result.text
    assert c.get('/api/papers/'+pid).json()['title']=='中文标题'
    assert c.get('/api/papers/'+pid).json()['page']==2
    assert '中文研究笔记' in c.get(f'/api/papers/{pid}/documents/notes').json()['content']
    assert hashlib.sha256((folder(pid)/'original.pdf').read_bytes()).hexdigest()==source_hash
    assert c.delete('/api/folders/'+a).status_code==200
    assert c.get('/api/papers/'+pid).status_code==200
    assert c.get('/api/papers?view=unfiled').json()
    assert c.delete('/api/papers/'+pid).status_code==400
    assert c.delete(f'/api/papers/{pid}?confirm={pid}').status_code==200

class FixtureServer(BaseHTTPRequestHandler):
    calls=0
    failures=0
    delay=.05
    def do_POST(self):
        type(self).calls+=1
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        time.sleep(type(self).delay)
        if type(self).failures:
            type(self).failures-=1
            self.send_response(503);self.end_headers();return
        # Explicit test-protocol fixture, never a real translation claim.
        content='【接口夹具，非真实翻译】中文字体、公式 E = mc^2 与引用 [1]。\n'+data['messages'][-1]['content']
        body=json.dumps({'choices':[{'message':{'content':content}}]},ensure_ascii=False).encode()
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass

def test_translation_resume_retry_cache_and_pdf(client,tmp_path):
    c=client
    server=ThreadingHTTPServer(('127.0.0.1',0),FixtureServer)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        s=settings();s.update({'api_base':f'http://127.0.0.1:{server.server_port}/v1','model':'protocol-fixture-only','api_key':'non-secret-test-key','retries':1})
        assert c.put('/api/settings',json=s).status_code==200
        assert c.get('/api/settings').json()['has_key']
        assert 'non-secret-test-key' not in (CONFIG/'settings.json').read_text('utf-8')
        assert protect(protect('中文测试Key'),True)=='中文测试Key'
        assert c.post('/api/settings/test').status_code==200
        pdf=create_paper(tmp_path/'翻译任务样本.pdf',doi='10.12345/translation.fixture')
        pid=upload(c,pdf)['id']
        with pdf.open('rb') as f:
            assert c.post(f'/api/papers/{pid}/chinese',files={'file':('人工附件.pdf',f)}).status_code==200
        legacy_hash=hashlib.sha256((folder(pid)/'translated.pdf').read_bytes()).hexdigest()
        FixtureServer.delay=.15;FixtureServer.failures=1
        j=c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True,'pages':[1,2]}).json();jid=j['id']
        assert c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True}).status_code==409
        deadline=time.time()+8
        while c.get('/api/jobs/'+jid).json()['completed']<1 and time.time()<deadline:time.sleep(.05)
        assert c.post(f'/api/jobs/{jid}/pause').status_code==200
        wait_job(c,jid,('paused',))
        deadline=time.time()+5
        while jid in translation.THREADS and time.time()<deadline:time.sleep(.05)
        checkpoint=c.get('/api/jobs/'+jid).json()['completed']
        assert checkpoint>=1
        init() # restart recovery preserves checkpoint
        assert c.get('/api/jobs/'+jid).json()['completed']==checkpoint
        assert c.post(f'/api/jobs/{jid}/resume').status_code==200
        result=wait_job(c,jid);assert result['status']=='completed',result
        assert result['completed']==result['total']
        out=folder(pid)/'translations/llm/translated.pdf'
        with fitz.open(out) as d:
            assert '中文字体' in d[0].get_text()
            assert len(d)>=4
            evidence=ROOT/'doc/验收截图';evidence.mkdir(exist_ok=True)
            d[0].get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save(evidence/'中文PDF字体检查.png')
        document=json.loads((folder(pid)/'translations/llm/translation.json').read_text('utf-8'))
        assert len(document['mapping'])==2 and document['mapping'][0]['paragraphs']
        assert (folder(pid)/'translations/llm/translated.md').exists()
        assert hashlib.sha256((folder(pid)/'translated.pdf').read_bytes()).hexdigest()==legacy_hash
        assert set(c.get('/api/papers/'+pid).json()['editions'])=={'legacy','llm'}
        initial_calls=FixtureServer.calls
        second=c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True,'pages':[1,2]}).json()
        assert wait_job(c,second['id'])['status']=='completed'
        assert FixtureServer.calls==initial_calls # all paragraphs from persisted cache
        deadline=time.time()+5
        while translation.THREADS and time.time()<deadline:time.sleep(.05)
        archive=DATA/'backups'/c.post('/api/backups').json()['name']
        translated_hash=hashlib.sha256(out.read_bytes()).hexdigest()
        with zipfile.ZipFile(archive) as z:
            assert f'data/library/{pid}/translations/llm/translated.pdf' in z.namelist()
        with archive.open('rb') as f:
            restored=c.post('/api/restore',files={'file':('engines.zip',f)},data={'confirm':'RESTORE'})
        assert restored.status_code==200,restored.text
        assert hashlib.sha256(out.read_bytes()).hexdigest()==translated_hash
        assert hashlib.sha256((folder(pid)/'translated.pdf').read_bytes()).hexdigest()==legacy_hash
        # Cancel and invalid ranges.
        assert c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True,'pages':[99]}).status_code==400
        for p in (DATA/'cache').glob('translation-*.json'):p.unlink()
        FixtureServer.delay=.3
        third=c.post(f'/api/papers/{pid}/jobs',json={'provider':'openai','external_consent':True,'pages':[1]}).json()
        assert c.post('/api/jobs/'+third['id']+'/cancel').status_code==200
        time.sleep(.5)
        assert c.get('/api/jobs/'+third['id']).json()['status']=='cancelled'
    finally:
        server.shutdown();server.server_close()

def test_security_and_bad_files(client,tmp_path):
    c=client
    assert c.post('/api/folders',json={'name':'x'},headers={'Origin':'https://evil.example'}).status_code==403
    assert c.get('/api/health',headers={'Host':'evil.example'}).status_code==403
    assert c.post('/api/folders',json={'name':'  '}).status_code==400
    bad=tmp_path/'坏文件.pdf';bad.write_bytes(b'not a pdf')
    assert upload(c,bad)['status']=='error'
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:z.writestr('../escape.txt','bad')
    assert c.post('/api/restore',files={'file':('bad.zip',archive.getvalue())},data={'confirm':'RESTORE'}).status_code==400
    assert c.post('/api/restore',files={'file':('broken.zip',b'not a zip')},data={'confirm':'RESTORE'}).status_code==400
    assert c.post('/api/ai/summary').status_code==501

def test_built_frontend_worker_mime(client):
    assets=ROOT/'app/frontend/dist/assets'
    workers=list(assets.glob('pdf.worker*.mjs'))
    if not workers:
        import pytest
        pytest.skip('先执行 npm run build，再验证生产静态资源')
    r=client.get('/assets/'+workers[0].name)
    assert r.status_code==200
    assert r.headers['content-type'].split(';')[0] in ('text/javascript','application/javascript')
    assert client.get('/').status_code==200

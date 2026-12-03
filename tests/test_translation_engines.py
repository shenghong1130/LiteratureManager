"""Protocol and persistence checks; these fixtures are not real translations."""
import hashlib
import json
import sys
import httpx
from app.backend import translation
from app.backend.core import db,folder,init,settings
from app.backend.services.translation.providers import ollama
from tests.fixtures import create_paper
from tests.test_system import upload


def test_ollama_native_non_thinking_protocol():
    seen=[]
    def reply(request):
        data=json.loads(request.content);seen.append(data)
        return httpx.Response(200,json={'message':{'content':'<think>fixture</think>接口夹具：FPGA 加速器。'},'done_reason':'stop'})
    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        result=ollama.complete({'api_base':'http://127.0.0.1:11434','model':'protocol-fixture'},[{'role':'user','content':'FPGA accelerator.'}],c)
    assert seen[0]['think'] is False and seen[0]['stream'] is False
    assert seen[0]['options']['num_ctx']==4096 and seen[0]['options']['num_thread']==4
    assert '<think>' not in result and 'FPGA' in result
    assert seen[0]['options']['num_batch']==32 and seen[0]['options']['use_mmap'] is True


def test_free_service_failure_never_falls_back(monkeypatch):
    from app.backend.services.translation.providers import siliconflowfree
    original=httpx.Client;seen=[]
    def reply(request):
        seen.append(request)
        if 'api1.' in request.url.host:return httpx.Response(500,text='upstream unavailable')
        raise httpx.ConnectError('protocol fixture',request=request)
    monkeypatch.setattr(siliconflowfree.httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(reply),**kw))
    result=siliconflowfree.health()
    assert result['available'] is False and result['endpoints'][0]['http_status']==500
    assert len(seen)==2 and all(r.url.path.endswith('/check') and not r.content for r in seen)
    import pytest
    with pytest.raises(RuntimeError,match='SiliconFlowFree'):siliconflowfree.require_available()


def test_pdf2zh_failed_future_never_publishes(client,tmp_path,monkeypatch,capsys):
    import importlib.util,logging
    from app.backend.core import ROOT
    from app.backend.services.translation.engines import pdf2zh_engine
    spec=importlib.util.spec_from_file_location('pdf2zh_worker_test',ROOT/'scripts/pdf2zh_worker.py')
    worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    record=logging.LogRecord('babeldoc',logging.WARNING,'fixture',1,'Exception in future %s: %s',('fixture','failed'),None)
    worker.TranslationFailureHandler().emit(record)
    assert 'translation_error' in capsys.readouterr().out
    pid=upload(client,create_paper(tmp_path/'失败发布保护.pdf',doi='10.12345/failed.publish'))['id']
    s=settings();s['pdf2zh_python']=sys.executable;client.put('/api/settings',json=s).raise_for_status()
    monkeypatch.setattr(translation,'launch',lambda jid:None)
    monkeypatch.setattr(pdf2zh_engine,'environment',lambda options:None)
    from app.backend.services.translation.providers import siliconflowfree
    monkeypatch.setattr(siliconflowfree,'require_available',lambda:None)
    class FailedWorker:
        pid=1
        stdout=['LM_EVENT {"type":"finish"}\n','LM_EVENT {"type":"translation_error"}\n']
        def wait(self):return 0
        def poll(self):return 0
    monkeypatch.setattr(pdf2zh_engine.subprocess,'Popen',lambda *args,**kwargs:FailedWorker())
    jid=client.post(f'/api/papers/{pid}/jobs',json={'engine':'pdf2zh','provider':'siliconflowfree','external_consent':True}).json()['id']
    pdf2zh_engine.run(jid)
    job=client.get('/api/jobs/'+jid).json()
    assert job['status']=='failed' and '未发布' in job['error']
    assert not (folder(pid)/'translations/pdf2zh').exists()


def test_pdf2zh_capabilities_consent_restart_and_file_isolation(client,tmp_path,monkeypatch):
    c=client;pdf=create_paper(tmp_path/'引擎隔离.pdf',doi='10.12345/engine.isolation')
    pid=upload(c,pdf)['id'];original=hashlib.sha256(pdf.read_bytes()).hexdigest()
    with pdf.open('rb') as f:assert c.post(f'/api/papers/{pid}/chinese',files={'file':('已有中文.pdf',f)}).status_code==200
    legacy=hashlib.sha256((folder(pid)/'translated.pdf').read_bytes()).hexdigest()
    s=settings();s['pdf2zh_python']=sys.executable;assert c.put('/api/settings',json=s).status_code==200
    monkeypatch.setattr(translation,'launch',lambda jid:None)
    body={'engine':'pdf2zh','provider':'siliconflowfree','pages':[1]}
    assert c.post(f'/api/papers/{pid}/jobs',json=body).status_code==400 # explicit external consent
    r=c.post(f'/api/papers/{pid}/jobs',json={**body,'external_consent':True});assert r.status_code==200,r.text
    job=r.json();jid=job['id'];assert job['engine']=='pdf2zh' and job['total']==100
    assert not job['capabilities']['pause'] and not job['capabilities']['resume']
    assert c.post(f'/api/jobs/{jid}/pause').status_code==400
    assert c.post(f'/api/jobs/{jid}/resume').status_code==400
    init();recovered=c.get('/api/jobs/'+jid).json()
    assert recovered['status']=='failed' and 'PDF2ZH' in recovered['error']
    assert c.post(f'/api/jobs/{jid}/cancel').status_code==200
    assert hashlib.sha256((folder(pid)/'translated.pdf').read_bytes()).hexdigest()==legacy
    assert hashlib.sha256((folder(pid)/'original.pdf').read_bytes()).hexdigest()==original
    assert c.get(f'/api/papers/{pid}/translations/pdf2zh/bilingual.pdf').status_code==404
    assert c.get(f'/api/papers/{pid}/translations/unknown/metadata.json').status_code==404


def test_llm_paragraph_scope_snapshot_and_restart(client,tmp_path,monkeypatch):
    c=client;pid=upload(c,create_paper(tmp_path/'段落选择.pdf',doi='10.12345/paragraph.scope'))['id']
    monkeypatch.setattr(translation,'launch',lambda jid:None)
    # No network request is made: only validation and persistence are under test.
    monkeypatch.setattr(ollama,'validate',lambda *args,**kwargs:None)
    source=c.get(f'/api/papers/{pid}/extraction').json()['pages'][0]['chunks'][0]
    body={'engine':'llm','provider':'ollama','pages':[1],'paragraph_ids':[source['id']]}
    job=c.post(f'/api/papers/{pid}/jobs',json=body).json();jid=job['id']
    assert job['total']==1 and job['options']['provider']=='ollama'
    assert 'api_key' not in job['options']
    with db() as con:
        assert con.execute('SELECT source FROM chunks WHERE job_id=?',(jid,)).fetchone()[0]==source['source']
    init();assert c.get('/api/jobs/'+jid).json()['status']=='paused'
    assert c.post(f'/api/jobs/{jid}/cancel').status_code==200
    assert c.post(f'/api/papers/{pid}/jobs',json={**body,'paragraph_ids':['missing']}).status_code==400

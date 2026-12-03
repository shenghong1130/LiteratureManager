"""Persisted resumable translation jobs. No mock implementation is used in production."""
import hashlib
import json
import re
import threading
import time
import uuid
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException
from .core import CONFIG, DATA, LOCK, atomic_text, db, folder, now, paper_row, settings, sync_meta, write_json
from .pdf_service import extract, generate_pdf

THREADS = {}
THREAD_LOCK = threading.Lock()

def validate_config(s):
    if not s.get('api_key') or not s.get('model') or not s.get('api_base'):
        raise HTTPException(400, '请先在设置中配置 API 地址、模型和 API Key')
    parsed = urlsplit(s['api_base'])
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(400, 'API 地址须为 http(s) URL，不能包含凭据、查询参数或片段')

def completion(s, text, prompt=None, client=None):
    validate_config(s)
    messages = [{'role':'system', 'content': prompt or s['prompt'] + '\nGlossary:\n' + json.dumps(s['glossary'], ensure_ascii=False)},
                {'role':'user','content':text}]
    owned = client is None
    client = client or httpx.Client(timeout=s['timeout'], follow_redirects=False, trust_env=False)
    try:
        r = client.post(s['api_base'].rstrip('/') + '/chat/completions', headers={'Authorization':'Bearer ' + s['api_key']},
                        json={'model':s['model'], 'messages':messages, 'temperature':0.1})
        if r.status_code >= 400:
            # Never reflect response bodies; a provider may echo the credential.
            raise RuntimeError(f'API 请求失败 HTTP {r.status_code}')
        try:
            result = r.json()['choices'][0]['message']['content']
        except (KeyError, IndexError, ValueError, TypeError):
            raise RuntimeError('API 返回格式无效，需要 OpenAI-compatible chat/completions')
        if not isinstance(result, str) or not result.strip():
            raise RuntimeError('API 返回空译文')
        # A bad response must not silently become a cached "successful" translation.
        from collections import Counter
        source_numbers = Counter(re.findall(r'\d+(?:\.\d+)?', text))
        result_numbers = Counter(re.findall(r'\d+(?:\.\d+)?', result))
        citations = re.findall(r'\[\d+(?:[\s,;–-]+\d+)*\]', text)
        if any(result_numbers[n] < count for n,count in source_numbers.items()) or any(mark not in result for mark in citations):
            raise RuntimeError('译文丢失数字或引用编号，一致性校验失败；将重试，持续失败可调整提示词后新建任务')
        return result.strip()
    finally:
        if owned:
            client.close()

def job_row(jid):
    with db() as c:
        row = c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
    if not row:
        raise HTTPException(404, '翻译任务不存在')
    r = dict(row)
    r['pages'] = json.loads(r['pages'])
    r['options'] = json.loads(r['options'])
    return r

def set_status(jid, status, error=''):
    with LOCK, db() as c:
        c.execute('UPDATE jobs SET status=?,error=?,updated_at=? WHERE id=?',(status,error,now(),jid))

def create_job(pid, pages):
    paper = paper_row(pid)
    if paper['pages'] == 0 or not (folder(pid)/'original.pdf').exists():
        raise HTTPException(400, '该文献暂无原始 PDF，不能创建翻译任务')
    s = settings(True)
    validate_config(s)
    pages = sorted(set(pages or range(1, paper['pages']+1)))
    if any(type(p) is not int or p < 1 or p > paper['pages'] for p in pages):
        raise HTTPException(400, '指定页码超出范围')
    parsed = extract(pid)
    selected = [p for p in parsed['pages'] if p['page'] in pages]
    missing = [p['page'] for p in selected if not p['chunks']]
    if missing:
        raise HTTPException(400, f'页面 {missing} 没有可提取文本，需要先 OCR；V1 不含 OCR')
    chunks = [c for p in selected for c in p['chunks']]
    jid = uuid.uuid4().hex
    options = {k:s[k] for k in ['api_base','model','prompt','glossary','timeout','retries']}
    with LOCK, db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE paper_id=? AND status IN ('queued','running','paused')",(pid,)).fetchone():
            raise HTTPException(409, '该文献已有未结束任务，请继续或取消后重新创建')
        if paper['translated_source'] == 'imported':
            raise HTTPException(409, '文献已关联用户导入的中文 PDF。请先导出并在译文菜单解除关联，再生成机器译文')
        c.execute('INSERT INTO jobs(id,paper_id,status,pages,options,total,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',
                  (jid,pid,'queued',json.dumps(pages),json.dumps(options,ensure_ascii=False),len(chunks),now(),now()))
        c.executemany('INSERT INTO chunks(job_id,id,source_page,source,section,bbox) VALUES(?,?,?,?,?,?)',
                      [(jid,x['id'],x['source_page'],x['source'],x['section'],json.dumps(x['bbox'])) for x in chunks])
    launch(jid)
    return job_row(jid)

def export(jid):
    job = job_row(jid)
    with db() as c:
        chunks = [dict(r) for r in c.execute('SELECT * FROM chunks WHERE job_id=? ORDER BY rowid',(jid,))]
    document = {'version':1, 'paper_id':job['paper_id'], 'title':paper_row(job['paper_id'])['title'],
                'job_id':jid, 'model':job['options']['model'], 'api_base':job['options']['api_base'], 'created_at':now(),
                'warning':'自动翻译需人工核对。每组译文后附对应原始页面，保留公式、图表和引用的可读性。', 'pages':[]}
    for p in job['pages']:
        parts = [{k:v for k,v in x.items() if k != 'job_id'} for x in chunks if x['source_page']==p]
        for x in parts:
            x['bbox'] = json.loads(x['bbox'])
        document['pages'].append({'page':p,'chunks':parts})
    path = folder(job['paper_id'])
    # Publish only complete output; a paused job never replaces a usable translation.
    document['mapping'] = generate_pdf(job['paper_id'], document)
    markdown = '# ' + document['title'] + '\n\n' + document['warning'] + '\n\n'
    for page in document['pages']:
        markdown += f"## 原文第 {page['page']} 页\n\n" + '\n\n'.join(x['translated'] for x in page['chunks']) + '\n\n'
    atomic_text(path/'translated.md', markdown)
    write_json(path/'translation.json',document)
    with db() as c:
        c.execute("UPDATE papers SET translated_source='generated' WHERE id=?",(job['paper_id'],))
    sync_meta(job['paper_id'])

def run(jid):
    provider = None
    try:
        job = job_row(jid)
        s = {**job['options'], 'api_key':settings(True)['api_key']}
        validate_config(s)
        provider = httpx.Client(timeout=s['timeout'], follow_redirects=False, trust_env=False)
        with LOCK, db() as c:
            c.execute("UPDATE jobs SET status='running',error='',updated_at=? WHERE id=? AND status='queued'",(now(),jid))
        with db() as c:
            chunks = [dict(r) for r in c.execute('SELECT * FROM chunks WHERE job_id=? AND translated IS NULL ORDER BY rowid',(jid,))]
        for chunk in chunks:
            if job_row(jid)['status'] != 'running':
                return
            key = hashlib.sha256(json.dumps({'options':job['options'],'source':chunk['source']},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            cache = DATA/'cache'/f'translation-{key}.json'
            if cache.exists():
                translated = json.loads(cache.read_text('utf-8'))['translated']
            else:
                for attempt in range(s['retries']+1):
                    try:
                        translated = completion(s,chunk['source'],client=provider)
                        write_json(cache, {'translated':translated})
                        break
                    except Exception:
                        if job_row(jid)['status'] != 'running':
                            return
                        if attempt == s['retries']:
                            raise
                        # Interruptible exponential backoff.
                        for _ in range(2**attempt * 5):
                            if job_row(jid)['status'] != 'running':
                                return
                            time.sleep(.2)
            with LOCK, db() as c:
                state = c.execute('SELECT status FROM jobs WHERE id=?',(jid,)).fetchone()
                if not state or state[0] == 'cancelled':
                    return
                c.execute('UPDATE chunks SET translated=? WHERE job_id=? AND id=?',(translated,jid,chunk['id']))
                c.execute('UPDATE jobs SET completed=(SELECT count(*) FROM chunks WHERE job_id=? AND translated IS NOT NULL),updated_at=? WHERE id=?',(jid,now(),jid))
            if job_row(jid)['status'] != 'running':
                return
        with LOCK:
            if job_row(jid)['status'] != 'running':
                return
            export(jid)
            set_status(jid,'completed')
            sync_meta(job['paper_id'])
    except Exception as e:
        try:
            if job_row(jid)['status'] not in ('cancelled','paused'):
                # Suppress raw httpx diagnostics, which can contain URL credentials.
                message = str(e) if isinstance(e,RuntimeError) else '翻译未完成：请检查连接、配置及 PDF，修改后点击继续'
                set_status(jid,'failed',message)
        except Exception:
            pass
    finally:
        if provider:
            provider.close()
        with THREAD_LOCK:
            THREADS.pop(jid,None)

def launch(jid):
    with THREAD_LOCK:
        if jid in THREADS:
            raise HTTPException(409, '上一次 API 请求正在收尾，请稍后继续（已完成段落会保存）')
        t = threading.Thread(target=run,args=(jid,),daemon=True,name='translation-'+jid[:8])
        THREADS[jid] = t
        t.start()

def control(jid, action):
    with LOCK:
        job = job_row(jid)
        if action == 'resume':
            if job['status'] not in ('paused','failed'):
                raise HTTPException(409,'仅暂停或失败的任务可以继续')
            validate_config({**job['options'],'api_key':settings(True)['api_key']})
            with THREAD_LOCK:
                if jid in THREADS:
                    raise HTTPException(409,'当前 API 请求正在收尾，请稍后继续')
            set_status(jid,'queued')
            launch(jid)
        elif action == 'pause':
            if job['status'] not in ('queued','running'):
                raise HTTPException(409,'任务当前不可暂停')
            set_status(jid,'paused')
        elif action == 'cancel':
            if job['status'] in ('completed','cancelled'):
                raise HTTPException(409,'任务已结束')
            set_status(jid,'cancelled')
        else:
            raise HTTPException(400,'无效任务操作')
    return job_row(jid)

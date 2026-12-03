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
    if s.get('provider') == 'ollama':
        from .services.translation.providers.ollama import validate
        return validate(s)
    if not s.get('api_key') or not s.get('model') or not s.get('api_base'):
        raise HTTPException(400, '请先在设置中配置 API 地址、模型和 API Key')
    parsed = urlsplit(s['api_base'])
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(400, 'API 地址须为 http(s) URL，不能包含凭据、查询参数或片段')

def completion(s, text, prompt=None, client=None):
    validate_config(s)
    messages = [{'role':'system', 'content': prompt or s['prompt'] + '\nGlossary:\n' + json.dumps(s['glossary'], ensure_ascii=False)},
                {'role':'user','content':text}]
    # Digit-bearing technical terms (e.g. 2D) must remain verifiable even when
    # their natural Chinese translation normally spells the number as a word.
    numeric_terms=sorted(set(re.findall(r'\b[A-Za-z]*\d+(?:\.\d+)?[A-Za-z]*\b',text)))
    if numeric_terms:
        messages[0]['content']+='\nCopy each occurrence of these source tokens literally into the translation; keep repetitions and do not spell digits as Chinese words: '+json.dumps(numeric_terms,ensure_ascii=False)
    acronyms=sorted(set(re.findall(r'\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*\b',text)))
    if acronyms:
        messages[0]['content']+='\nThese are literal acronyms or identifiers, not words to expand. Preserve them verbatim and never guess their expanded names: '+json.dumps(acronyms)
    owned = client is None
    client = client or httpx.Client(timeout=s['timeout'], follow_redirects=False, trust_env=False)
    try:
        from .services.translation.providers import ollama, openai_compatible
        result = (ollama if s.get('provider') == 'ollama' else openai_compatible).complete(s,messages,client)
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
    r['options'].setdefault('engine','llm')
    r['options'].setdefault('provider','openai')
    r['engine'] = r['options'].get('engine','llm')
    from .services.translation.engines.base import CAPABILITIES
    r['capabilities'] = CAPABILITIES[r['engine']]
    r['stage'] = r['options'].get('stage','')
    return r

def set_status(jid, status, error=''):
    with LOCK, db() as c:
        c.execute('UPDATE jobs SET status=?,error=?,updated_at=? WHERE id=?',(status,error,now(),jid))

def create_job(pid, pages=None, engine='llm', provider=None, paragraph_ids=None, external_consent=False):
    paper = paper_row(pid)
    if paper['pages'] == 0 or not (folder(pid)/'original.pdf').exists():
        raise HTTPException(400, '该文献暂无原始 PDF，不能创建翻译任务')
    s = settings(True)
    if engine not in ('llm','pdf2zh'): raise HTTPException(400,'未知翻译引擎')
    provider = provider or ('ollama' if engine == 'llm' else 'siliconflowfree')
    if provider not in (('ollama','openai') if engine == 'llm' else ('ollama','siliconflowfree')):
        raise HTTPException(400,'引擎不支持所选服务')
    if provider == 'ollama':
        s.update(api_base=s['ollama_host'],model=s['ollama_model'],timeout=s['ollama_timeout'],provider=provider)
        from .services.translation.providers.ollama import validate
        s['versions']=validate(s,probe=True) or {}
    elif provider == 'openai': validate_config(s)
    else: s.update(api_base='',model='SiliconFlowFree')
    if provider != 'ollama' and not external_consent:
        raise HTTPException(400,'请确认允许将论文文本发送至外部翻译服务')
    if engine == 'pdf2zh':
        if paragraph_ids: raise HTTPException(400,'PDF2ZH 只支持按页或全文翻译')
        from pathlib import Path
        if not Path(s['pdf2zh_python']).is_file(): raise HTTPException(400,'PDF2ZH 独立 Python 尚未安装，请检查设置')
    pages = sorted(set(pages or range(1, paper['pages']+1)))
    if any(type(p) is not int or p < 1 or p > paper['pages'] for p in pages):
        raise HTTPException(400, '指定页码超出范围')
    parsed = extract(pid)
    selected = [p for p in parsed['pages'] if p['page'] in pages]
    missing = [p['page'] for p in selected if not p['chunks']]
    if missing and not paragraph_ids:
        raise HTTPException(400, f'页面 {missing} 没有可提取文本，需要先 OCR；V1 不含 OCR')
    chunks = [c for p in selected for c in p['chunks']]
    if paragraph_ids:
        ids = set(paragraph_ids)
        if not ids or not ids <= {x['id'] for x in chunks}: raise HTTPException(400,'段落 ID 不存在或不在选定页内')
        chunks = [x for x in chunks if x['id'] in ids]
        pages = sorted({x['source_page'] for x in chunks})
    jid = uuid.uuid4().hex
    options = {k:s[k] for k in ['api_base','model','prompt','glossary','timeout','retries']}
    options.update(engine=engine,provider=provider,paragraph_ids=paragraph_ids or [],external_consent=external_consent)
    options['versions']=s.get('versions',{})
    if engine == 'pdf2zh':
        options.update({k:s[k] for k in ('pdf2zh_python','pdf2zh_cache','pdf2zh_assets')})
    with LOCK, db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running')").fetchone():
            raise HTTPException(409, '已有运行任务；本机按单任务执行以限制内存占用')
        with THREAD_LOCK:
            for active_id in THREADS:
                state=c.execute('SELECT status FROM jobs WHERE id=?',(active_id,)).fetchone()
                if state and state[0]!='completed':
                    raise HTTPException(409,'上一任务的请求或子进程正在收尾，请稍后创建')
        for row in c.execute("SELECT options FROM jobs WHERE paper_id=? AND status='paused'",(pid,)):
            if json.loads(row['options']).get('engine','llm') == engine:
                raise HTTPException(409,'该引擎已有暂停任务，请继续或取消后重新创建')
        c.execute('INSERT INTO jobs(id,paper_id,status,pages,options,total,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',
                  (jid,pid,'queued',json.dumps(pages),json.dumps(options,ensure_ascii=False),100 if engine=='pdf2zh' else len(chunks),now(),now()))
        c.executemany('INSERT INTO chunks(job_id,id,source_page,source,section,bbox) VALUES(?,?,?,?,?,?)',
                      [(jid,x['id'],x['source_page'],x['source'],x['section'],json.dumps(x['bbox'])) for x in chunks])
    launch(jid)
    return job_row(jid)

def export(jid):
    from .services.translation.engines.llm_engine import export_result
    return export_result(job_row(jid))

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
                    except Exception as exc:
                        if job_row(jid)['status'] != 'running':
                            return
                        if attempt == s['retries']:
                            raise
                        with LOCK, db() as c:
                            detail=str(exc) if isinstance(exc,RuntimeError) else '服务连接失败'
                            c.execute("UPDATE jobs SET error=?,updated_at=? WHERE id=? AND status='running'",
                                      (f"段落 {chunk['id']} 重试 {attempt+1}/{s['retries']}：{detail}",now(),jid))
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
                c.execute("UPDATE jobs SET completed=(SELECT count(*) FROM chunks WHERE job_id=? AND translated IS NOT NULL),error='',updated_at=? WHERE id=?",(jid,now(),jid))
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
        target = run
        if job_row(jid)['engine'] == 'pdf2zh':
            from .services.translation.engines.pdf2zh_engine import run as target
        t = threading.Thread(target=target,args=(jid,),daemon=True,name='translation-'+jid[:8])
        THREADS[jid] = t
        t.start()

def control(jid, action):
    with LOCK:
        job = job_row(jid)
        if job['engine'] == 'pdf2zh' and action in ('pause','resume'):
            raise HTTPException(400,'PDF2ZH 不支持暂停或断点恢复；可取消后新建任务，官方缓存将被复用')
        if action == 'resume':
            if job['status'] not in ('paused','failed'):
                raise HTTPException(409,'仅暂停或失败的任务可以继续')
            validate_config({**job['options'],'api_key':settings(True)['api_key']})
            with db() as c:
                if c.execute("SELECT 1 FROM jobs WHERE id!=? AND status IN ('queued','running')",(jid,)).fetchone():
                    raise HTTPException(409,'已有运行任务，请等待完成后继续')
            with THREAD_LOCK:
                if jid in THREADS:
                    raise HTTPException(409,'当前 API 请求正在收尾，请稍后继续')
                if THREADS:raise HTTPException(409,'其他任务仍在收尾，请稍后继续')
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
            if job['engine'] == 'pdf2zh':
                from .services.translation.engines.pdf2zh_engine import cancel
                cancel(jid)
        else:
            raise HTTPException(400,'无效任务操作')
    return job_row(jid)

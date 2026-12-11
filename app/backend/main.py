import hashlib
import json
import mimetypes
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
from typing import Literal

import pymupdf as fitz
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .core import ROOT, CONFIG, DATA, LOCK, SUMMARY, atomic_text, db, folder, init, now, paper_row, protect, settings, sync_meta, write_json
from .pdf_service import extract, metadata, normalize_doi
from . import translation, backup as backups
from .services.translation import manager

# Windows registry MIME mappings can override Python's .mjs default.
# Module workers require a JavaScript MIME type in Chromium.
mimetypes.init()
mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('application/wasm', '.wasm')

@asynccontextmanager
async def lifespan(app):
    init()
    yield

app = FastAPI(title='LiteratureManager',version='1.0.0',lifespan=lifespan)

@app.middleware('http')
async def local_only(request:Request, call_next):
    host = request.headers.get('host','').split(':')[0]
    if host not in ('127.0.0.1','localhost','testserver'):
        return JSONResponse({'detail':'仅允许本地访问'},status_code=403)
    origin = request.headers.get('origin')
    if request.method not in ('GET','HEAD','OPTIONS') and origin and origin not in ('http://127.0.0.1:8000','http://localhost:8000','http://127.0.0.1:5173','http://localhost:5173'):
        return JSONResponse({'detail':'不允许跨站写入'},status_code=403)
    return await call_next(request)

@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({'detail':str(exc)},status_code=400)

@app.exception_handler(zipfile.BadZipFile)
async def bad_zip(request, exc):
    return JSONResponse({'detail':'备份不是有效 ZIP 文件或已损坏'},status_code=400)

@app.get('/api/health')
def health():
    return {'status':'ok','version':'1.0.0'}

class FolderInput(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    parent_id:str|None=None

@app.get('/api/folders')
def folders():
    with db() as c:
        return [dict(r) for r in c.execute('SELECT * FROM folders ORDER BY name')]

def valid_parent(c, parent, own=None):
    seen = {own} if own else set()
    while parent:
        if parent in seen:
            raise HTTPException(400,'目录不能移动到自身或子目录中')
        seen.add(parent)
        row = c.execute('SELECT parent_id FROM folders WHERE id=?',(parent,)).fetchone()
        if not row:
            raise HTTPException(404,'父目录不存在')
        parent = row[0]

@app.post('/api/folders')
def new_folder(data:FolderInput):
    name = data.name.strip()
    if not name: raise ValueError('目录名称不能为空')
    with LOCK, db() as c:
        valid_parent(c,data.parent_id)
        fid = uuid.uuid4().hex
        c.execute('INSERT INTO folders VALUES(?,?,?)',(fid,name,data.parent_id))
    return {'id':fid,'name':name,'parent_id':data.parent_id}

@app.patch('/api/folders/{fid}')
def edit_folder(fid:str,data:FolderInput):
    with LOCK, db() as c:
        if not c.execute('SELECT 1 FROM folders WHERE id=?',(fid,)).fetchone(): raise HTTPException(404,'目录不存在')
        valid_parent(c,data.parent_id,fid)
        if not data.name.strip(): raise ValueError('目录名称不能为空')
        c.execute('UPDATE folders SET name=?,parent_id=? WHERE id=?',(data.name.strip(),data.parent_id,fid))
    return {'ok':True}

@app.delete('/api/folders/{fid}')
def delete_folder(fid:str):
    with LOCK, db() as c:
        c.execute('DELETE FROM folders WHERE id=?',(fid,))
    return {'ok':True,'message':'目录及子目录已删除，原始文献仍保留'}

@app.get('/api/papers')
def papers(q:str='',view:str='all',folder_id:str|None=None,sort:str='created_at'):
    with db() as c:
        sql, params = 'SELECT p.* FROM papers p WHERE 1=1', []
        if q:
            sql += " AND (title LIKE ? OR authors LIKE ? OR keywords LIKE ? OR doi LIKE ?)"
            params += ['%'+q+'%']*4
        if view == 'favorites': sql += ' AND favorite=1'
        if view == 'recent': sql += ' AND last_read IS NOT NULL'
        if view == 'unfiled': sql += ' AND NOT EXISTS(SELECT 1 FROM paper_folders pf WHERE pf.paper_id=p.id)'
        if folder_id:
            sql += ' AND EXISTS(SELECT 1 FROM paper_folders pf WHERE pf.paper_id=p.id AND folder_id=?)'
            params.append(folder_id)
        order = {'title':'title COLLATE NOCASE ASC','year':'year DESC','created_at':'created_at DESC','last_read':'last_read DESC'}.get(sort,'created_at DESC')
        if view == 'recent': order = 'last_read DESC'
        rows = c.execute(sql+' ORDER BY '+order,params).fetchall()
        return [paper_row(r['id'],c) for r in rows]

def save_upload(upload, destination):
    total, digest = 0, hashlib.sha256()
    with open(destination,'wb') as out:
        while piece := upload.file.read(1024*1024):
            total += len(piece)
            if total > 512*1024**2: raise ValueError('单个 PDF 不得超过 512MB')
            digest.update(piece)
            out.write(piece)
    if not total: raise ValueError('文件为空')
    return digest.hexdigest()

def import_pdf(upload, folder_id=None, metadata_override=None):
    """Shared by HTTP imports and the offline Zotero migration; overrides are internal only."""
    with tempfile.TemporaryDirectory(dir=DATA/'cache') as temp:
        src = Path(temp)/'upload.pdf'
        digest = save_upload(upload,src)
        meta = metadata(src, upload.filename or 'Untitled.pdf')
        if metadata_override is not None:
            for key in ('title','authors','year','doi','keywords'):
                if key in metadata_override:
                    meta[key] = metadata_override[key]
            meta['doi'] = normalize_doi(meta['doi'])
        with LOCK, db() as c:
            duplicate = c.execute('SELECT id FROM papers WHERE hash=? OR (doi != ? AND doi=?)',(digest,'',meta['doi'])).fetchone()
            if folder_id and not c.execute('SELECT 1 FROM folders WHERE id=?',(folder_id,)).fetchone():
                raise ValueError('目标目录不存在')
            if duplicate:
                pid, status = duplicate[0], 'duplicate'
                if folder_id:
                    c.execute('INSERT OR IGNORE INTO paper_folders VALUES(?,?)',(pid,folder_id))
            else:
                pid, status = uuid.uuid4().hex, 'imported'
                location = folder(pid)
                location.mkdir()
                shutil.copyfile(src,location/'original.pdf')
                try:
                    c.execute('INSERT INTO papers(id,title,authors,year,doi,keywords,hash,pages,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                              (pid,meta['title'],meta['authors'],meta['year'],meta['doi'],meta['keywords'],digest,meta['pages'],now()))
                    if folder_id: c.execute('INSERT INTO paper_folders VALUES(?,?)',(pid,folder_id))
                except Exception:
                    shutil.rmtree(location)
                    raise
        sync_meta(pid)
        return {'filename':upload.filename,'status':status,'id':pid}

@app.post('/api/papers/import')
def import_papers(files:list[UploadFile]=File(...),folder_id:str|None=Form(None)):
    results = []
    for upload in files:
        try:
            results.append(import_pdf(upload, folder_id))
        except Exception as e:
            detail = str(e) if isinstance(e,ValueError) else '无法读取 PDF，请检查文件格式、加密状态或目录'
            results.append({'filename':upload.filename,'status':'error','error':detail})
    return results

@app.get('/api/papers/{pid}')
def paper(pid:str): return paper_row(pid)

class PaperEdit(BaseModel):
    title:str|None=Field(default=None,max_length=1000)
    authors:str|None=Field(default=None,max_length=1000)
    year:str|None=Field(default=None,max_length=20)
    doi:str|None=Field(default=None,max_length=500)
    keywords:str|None=Field(default=None,max_length=2000)
    favorite:bool|None=None
    folder_ids:list[str]|None=None

@app.patch('/api/papers/{pid}')
def edit_paper(pid:str,data:PaperEdit):
    with LOCK, db() as c:
        paper_row(pid,c)
        values = data.model_dump(exclude_none=True)
        fids = values.pop('folder_ids',None)
        if 'title' in values:
            values['title'] = values['title'].strip()
            if not values['title']: raise ValueError('标题不能为空')
        if 'doi' in values: values['doi'] = normalize_doi(values['doi'])
        try:
            for key,value in values.items(): c.execute(f'UPDATE papers SET {key}=? WHERE id=?',(value,pid))
            if fids is not None:
                for fid in set(fids):
                    if not c.execute('SELECT 1 FROM folders WHERE id=?',(fid,)).fetchone(): raise ValueError('分类不存在')
                c.execute('DELETE FROM paper_folders WHERE paper_id=?',(pid,))
                c.executemany('INSERT INTO paper_folders VALUES(?,?)',[(pid,x) for x in set(fids)])
        except sqlite3.IntegrityError:
            raise HTTPException(409,'该 DOI 已被另一篇文献使用')
    sync_meta(pid)
    return paper_row(pid)

class Progress(BaseModel):
    page:int=Field(ge=1)

@app.put('/api/papers/{pid}/progress')
def progress(pid:str,data:Progress):
    with LOCK, db() as c:
        p = paper_row(pid,c)
        if data.page > p['pages']: raise ValueError('页码超出文献范围')
        c.execute('UPDATE papers SET page=?,progress=?,last_read=? WHERE id=?',(data.page,data.page/p['pages'],now(),pid))
    sync_meta(pid)
    return {'ok':True}

class ReadingState(BaseModel):
    page:int=Field(default=1,ge=1,le=100000)
    offset:float=Field(default=0,ge=0,le=1)
    at_top:bool=False
    zoom:float=Field(default=1,ge=.25,le=4)
    fit:Literal['width','page','custom']='width'
    tab:Literal['original','chinese','bilingual','dual','summary','notes']='original'
    edition:Literal['legacy','llm','pdf2zh']='llm'
    collapsed:bool=False
    comparison:Literal['pdf','paragraph']='pdf'

@app.get('/api/papers/{pid}/reading-state')
def reading_states(pid:str):
    paper_row(pid)
    with db() as c:
        return {r['view_key']:json.loads(r['state']) for r in c.execute('SELECT view_key,state FROM reading_states WHERE paper_id=?',(pid,))}

@app.put('/api/papers/{pid}/reading-state/{view_key}')
def save_reading_state(pid:str,view_key:str,data:ReadingState):
    import re
    if not re.fullmatch('[a-z0-9_-]{1,64}',view_key):raise ValueError('阅读视图标识无效')
    with LOCK,db() as c:
        paper_row(pid,c)
        c.execute('INSERT INTO reading_states VALUES(?,?,?,?) ON CONFLICT(paper_id,view_key) DO UPDATE SET state=excluded.state,updated_at=excluded.updated_at',
                  (pid,view_key,json.dumps(data.model_dump()),now()))
    return {'ok':True}

@app.delete('/api/papers/{pid}')
def delete_paper(pid:str,confirm:str=''):
    if confirm != pid: raise HTTPException(400,'永久删除需要确认文献 ID')
    with LOCK, db() as c:
        paper_row(pid,c)
        if c.execute("SELECT 1 FROM jobs WHERE paper_id=? AND status IN ('queued','running','paused')",(pid,)).fetchone():
            raise HTTPException(409,'请先取消该文献未完成的翻译任务')
        with translation.THREAD_LOCK:
            active = [j for j in translation.THREADS if c.execute('SELECT 1 FROM jobs WHERE id=? AND paper_id=?',(j,pid)).fetchone()]
            if active: raise HTTPException(409,'API 请求正在收尾，请稍后删除')
        c.execute('DELETE FROM papers WHERE id=?',(pid,))
        shutil.rmtree(folder(pid))
        (DATA/'cache'/f'{pid}-extraction.json').unlink(missing_ok=True)
    return {'ok':True}

@app.get('/api/papers/{pid}/files/{name}')
def get_file(pid:str,name:str,download:bool=False):
    paper_row(pid)
    if name not in ['original.pdf','translated.pdf','translated.md','translation.json','metadata.json','summary.md','notes.md']:
        raise HTTPException(404,'文件不存在')
    path = folder(pid)/name
    if not path.exists(): raise HTTPException(404,'该文件尚未生成')
    return FileResponse(path,filename=name if download else None,media_type='application/pdf' if name.endswith('.pdf') else None)

@app.post('/api/papers/{pid}/chinese')
def import_chinese(pid:str,file:UploadFile=File(...)):
    paper_row(pid)
    with LOCK, tempfile.TemporaryDirectory(dir=DATA/'cache') as temp:
        with db() as c:
            if c.execute("SELECT 1 FROM jobs WHERE paper_id=? AND status IN ('queued','running','paused')",(pid,)).fetchone():
                raise HTTPException(409,'请先结束翻译任务')
        path = Path(temp)/'chinese.pdf'
        save_upload(file,path)
        metadata(path,file.filename or '中文.pdf')
        shutil.copyfile(path,folder(pid)/'translated.pdf')
        for name in ['translated.md','translation.json']:
            (folder(pid)/name).unlink(missing_ok=True)
        with db() as c: c.execute("UPDATE papers SET translated_source='imported' WHERE id=?",(pid,))
        sync_meta(pid)
    return {'ok':True,'message':'已关联；外部 PDF 不具备段落映射，采用同页定位'}

@app.delete('/api/papers/{pid}/chinese')
def unlink_chinese(pid:str,confirm:bool=False):
    if not confirm: raise ValueError('请确认解除译文关联')
    with LOCK,db() as c:
        paper_row(pid,c)
        if c.execute("SELECT 1 FROM jobs WHERE paper_id=? AND status IN ('queued','running','paused')",(pid,)).fetchone():
            raise HTTPException(409,'请先结束翻译任务')
        for name in ['translated.pdf','translated.md','translation.json']: (folder(pid)/name).unlink(missing_ok=True)
        c.execute("UPDATE papers SET translated_source='' WHERE id=?",(pid,))
    sync_meta(pid)
    return {'ok':True}

@app.get('/api/papers/{pid}/documents/{kind}')
def read_document(pid:str,kind:str):
    paper_row(pid)
    if kind not in ('summary','notes'): raise HTTPException(404)
    path = folder(pid)/(kind+'.md')
    return {'content':path.read_text('utf-8') if path.exists() else (SUMMARY if kind=='summary' else '')}

@app.get('/api/papers/{pid}/figures/{asset_path:path}')
def paper_figure(pid:str,asset_path:str):
    """Serve only this paper's figure tree, including resolved symlink checks."""
    paper_row(pid)
    if not asset_path or any(x in asset_path for x in ('\\', ':', '\x00')):
        raise HTTPException(404,'图片不存在')
    parts=asset_path.split('/')
    if any(p in ('','..','.') for p in parts):
        raise HTTPException(404,'图片不存在')
    base=folder(pid).resolve()
    figures=base/'figures'
    path=(figures/asset_path).resolve()
    if not path.is_relative_to(figures) or not path.is_relative_to(base) or not path.is_file():
        raise HTTPException(404,'图片不存在')
    media={'.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg',
           '.webp':'image/webp','.gif':'image/gif'}.get(path.suffix.lower())
    if not media: raise HTTPException(404,'图片格式不支持')
    return FileResponse(path,media_type=media,headers={
        'Content-Security-Policy':"sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:",
        'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-cache'})

class DocumentInput(BaseModel):
    content:str=Field(max_length=2000000)

@app.put('/api/papers/{pid}/documents/{kind}')
def save_document(pid:str,kind:str,data:DocumentInput):
    with LOCK:
        paper_row(pid)
        if kind not in ('summary','notes'): raise HTTPException(404)
        atomic_text(folder(pid)/(kind+'.md'),data.content)
    return {'ok':True}

@app.get('/api/papers/{pid}/extraction')
def extraction(pid:str):
    paper_row(pid)
    with LOCK: return extract(pid)

class JobInput(BaseModel):
    pages:list[int]|None=None
    engine:str='llm'
    provider:str|None=None
    paragraph_ids:list[str]|None=None
    external_consent:bool=False

@app.post('/api/papers/{pid}/jobs')
def new_job(pid:str,data:JobInput): return manager.create(pid,**data.model_dump())

@app.get('/api/jobs')
def jobs():
    with db() as c: ids=[r[0] for r in c.execute('SELECT id FROM jobs ORDER BY created_at DESC')]
    return [manager.get(jid) for jid in ids]

@app.get('/api/jobs/{jid}')
def job(jid:str): return manager.get(jid)

@app.post('/api/jobs/{jid}/{action}')
def control_job(jid:str,action:str): return manager.control(jid,action)

@app.get('/api/papers/{pid}/translations/{engine}/{name}')
def translation_file(pid:str,engine:str,name:str,download:bool=False):
    paper_row(pid)
    allowed={'llm':{'translated.pdf','translated.md','translation.json','metadata.json'},
             'pdf2zh':{'translated.pdf','bilingual.pdf','metadata.json'}}
    if engine not in allowed or name not in allowed[engine]:raise HTTPException(404)
    path=folder(pid)/'translations'/engine/name
    if not path.is_file():raise HTTPException(404,'该译本文件尚未生成')
    return FileResponse(path,filename=name if download else None,media_type='application/pdf' if name.endswith('.pdf') else None)

@app.get('/api/settings')
def get_settings(): return settings()

class SettingsInput(BaseModel):
    api_base:str=Field(max_length=2000)
    model:str=Field(max_length=200)
    api_key:str|None=Field(default=None,max_length=10000)
    clear_key:bool=False
    timeout:int=Field(default=90,ge=5,le=600)
    retries:int=Field(default=3,ge=0,le=6)
    glossary:dict[str,str]=Field(default_factory=dict)
    prompt:str=Field(min_length=1,max_length=20000)
    ollama_host:str=Field(default='http://127.0.0.1:11434',max_length=2000)
    ollama_model:str=Field(default='qwen3.5:2b-q4_K_M',max_length=200)
    ollama_timeout:int=Field(default=1800,ge=30,le=7200)
    pdf2zh_python:str=Field(default=r'D:\app\PDF2ZH\.venv\Scripts\python.exe',max_length=2000)
    pdf2zh_cache:str=Field(default=r'D:\data\PDF2ZH\cache',max_length=2000)
    pdf2zh_assets:str=Field(default=r'D:\data\PDF2ZH\assets',max_length=2000)

@app.put('/api/settings')
def update_settings(data:SettingsInput):
    with LOCK:
        path = CONFIG/'settings.json'
        s = json.loads(path.read_text('utf-8')) if path.exists() else {}
        for k in ['api_base','model','timeout','retries','ollama_host','ollama_model','ollama_timeout','pdf2zh_python','pdf2zh_cache','pdf2zh_assets']:
            s[k]=getattr(data,k).strip() if isinstance(getattr(data,k),str) else getattr(data,k)
        if data.clear_key: s.pop('key_blob',None)
        elif data.api_key: s['key_blob']=protect(data.api_key)
        write_json(path,s)
        write_json(CONFIG/'glossary.json',data.glossary)
        atomic_text(CONFIG/'translation_prompt.txt',data.prompt)
    return settings()

@app.post('/api/settings/test')
def test_connection():
    try:
        answer = translation.completion(settings(True),'Translate this sentence: This is a connection test.')
        return {'ok':True,'response':answer}
    except HTTPException: raise
    except Exception as e:
        raise HTTPException(502,str(e) if isinstance(e,RuntimeError) else '连接失败，请检查 API 地址、网络及配置')

@app.get('/api/translation/engines')
def engine_status():
    from .services.translation.providers import ollama
    from .services.translation.engines import pdf2zh_engine
    from .services.translation.engines.base import CAPABILITIES
    s=settings();result={'capabilities':CAPABILITIES}
    try:result['ollama']={'available':True,**ollama.models(s['ollama_host'])}
    except Exception:result['ollama']={'available':False,'error':'无法连接本机 Ollama'}
    try:result['pdf2zh']={'available':True,**pdf2zh_engine.probe(s)}
    except Exception:result['pdf2zh']={'available':False,'error':'PDF2ZH 独立环境尚不可用'}
    return result

class TranslationTest(BaseModel):
    provider:str='ollama'

@app.post('/api/translation/test')
def local_translation_test(data:TranslationTest):
    if data.provider!='ollama':raise HTTPException(400,'外部服务请使用设置中的连接测试或显式创建翻译任务')
    s=settings(True);s.update(provider='ollama',api_base=s['ollama_host'],model=s['ollama_model'],timeout=s['ollama_timeout'])
    try:
        from .services.translation.providers.ollama import validate
        validate(s,probe=True)
        return {'ok':True,'response':translation.completion(s,'High-level synthesis generates FPGA accelerators.')}
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Ollama 推理失败，请检查模型及本机资源')

@app.post('/api/backups')
def create_backup():
    path = backups.backup()
    return {'name':path.name,'url':'/api/backups/'+path.name}

@app.get('/api/backups')
def list_backups():
    return [{'name':p.name,'size':p.stat().st_size} for p in sorted((DATA/'backups').glob('*.zip'),reverse=True)]

@app.get('/api/backups/{name}')
def download_backup(name:str):
    if Path(name).name != name or not name.endswith('.zip'): raise HTTPException(404)
    path = DATA/'backups'/name
    if not path.is_file(): raise HTTPException(404)
    return FileResponse(path,filename=name)

@app.post('/api/restore')
def restore(file:UploadFile=File(...),confirm:str=Form(...)):
    if confirm != 'RESTORE': raise ValueError('恢复需要明确确认')
    with tempfile.TemporaryDirectory(dir=DATA/'backups') as temp:
        path = Path(temp)/'restore.zip'
        # Restore limit 512MB for uploaded archives; CLI supports larger local backups.
        save_upload(file,path)
        previous = backups.restore(path)
    return {'ok':True,'previous_backup':previous.name}

# Future AI providers implement these operations without coupling to storage/UI.
@app.post('/api/ai/{operation}')
def future_ai(operation:str):
    raise HTTPException(501,'V1.0 预留接口：自动总结、论文问答及多文献分析将在后续版本提供')

frontend = ROOT/'app/frontend/dist'
if frontend.exists():
    app.mount('/',StaticFiles(directory=frontend,html=True),name='frontend')

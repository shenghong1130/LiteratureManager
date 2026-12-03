"""Supervise the official PDF2ZH interpreter; persist actual progress events."""
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
import pymupdf
from ....core import DATA, ROOT, LOCK, db, folder, now, sync_meta, write_json
from .llm_engine import provenance, publish

PROCESSES={}
PROCESS_LOCK=threading.Lock()


def environment(options):
    # Redirect only this subprocess's home. Never change the user's real profile.
    env=os.environ.copy();home=Path(options['pdf2zh_cache'])/'home';home.mkdir(parents=True,exist_ok=True)
    for key in ('LM_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','SILICONFLOW_API_KEY','DEEPSEEK_API_KEY'):
        env.pop(key,None)
    env.update(USERPROFILE=str(home),HOME=str(home),PYTHONUTF8='1',PYTHONUNBUFFERED='1',
               NO_PROXY='*',
               HF_HOME=str(Path(options['pdf2zh_assets'])/'huggingface'),
               XDG_CACHE_HOME=str(Path(options['pdf2zh_cache'])))
    assets=Path(options['pdf2zh_assets']).resolve();assets.mkdir(parents=True,exist_ok=True)
    link=home/'.cache'/'babeldoc';link.parent.mkdir(parents=True,exist_ok=True)
    if not link.exists():
        if os.name=='nt':
            env.update(LM_BABELDOC_LINK=str(link),LM_BABELDOC_ASSETS=str(assets))
            subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',
                            "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:LM_BABELDOC_LINK -Target $env:LM_BABELDOC_ASSETS | Out-Null"],
                           env=env,check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        else:link.symlink_to(assets,target_is_directory=True)
    if link.resolve()!=assets:raise RuntimeError('BabelDOC 缓存目录未正确关联到配置的资源目录，请检查设置')
    return env


def probe(options):
    result=subprocess.run([options['pdf2zh_python'],str(ROOT/'scripts/pdf2zh_worker.py'),'--probe'],
        capture_output=True,text=True,encoding='utf-8',timeout=45,env=environment(options),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    for line in result.stdout.splitlines():
        if line.startswith('LM_EVENT '):return json.loads(line[9:])
    raise RuntimeError('PDF2ZH 独立环境不可用；请检查安装和设置')


def cancel(jid):
    with PROCESS_LOCK:p=PROCESSES.get(jid)
    if p and p.poll() is None:
        if os.name=='nt':
            subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        else:p.terminate()


def run(jid):
    from .... import translation as tasks
    stage=None;p=None
    try:
        job=tasks.job_row(jid);options=job['options']
        if options['provider']=='siliconflowfree':
            from ..providers.siliconflowfree import require_available
            require_available()
        work=DATA/'cache'/'pdf2zh'/jid;work.mkdir(parents=True,exist_ok=True)
        output=work/'output';output.mkdir(exist_ok=True)
        request=work/'request.json'
        write_json(request,{'input':str(folder(job['paper_id'])/'original.pdf'),'output':str(output),
                            'pages':job['pages'],'options':options})
        with LOCK:
            if tasks.job_row(jid)['status']!='queued':return
            tasks.set_status(jid,'running')
            p=subprocess.Popen([options['pdf2zh_python'],str(ROOT/'scripts/pdf2zh_worker.py'),str(request)],
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',
                env=environment(options),creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            with PROCESS_LOCK:PROCESSES[jid]=p
        finish=None;translation_error=False
        with (work/'worker.log').open('w',encoding='utf-8') as log:
            for line in p.stdout:
                log.write(line);log.flush()
                if tasks.job_row(jid)['status']=='cancelled':cancel(jid);return
                if not line.startswith('LM_EVENT '):continue
                event=json.loads(line[9:])
                if event['type']=='finish':finish=event
                if event['type']=='translation_error':translation_error=True
                if 'overall_progress' in event:
                    options['stage']=event.get('stage','')
                    with LOCK,db() as c:
                        c.execute("UPDATE jobs SET completed=?,options=?,updated_at=? WHERE id=? AND status='running'",
                                  (min(99,max(0,int(event['overall_progress']))),json.dumps(options,ensure_ascii=False),now(),jid))
        code=p.wait()
        if tasks.job_row(jid)['status']=='cancelled':return
        if translation_error:raise RuntimeError('PDF2ZH 存在最终失败的段落，未发布不完整译本；请检查免费服务状态或手动选择 Ollama')
        if code or not finish:raise RuntimeError('PDF2ZH 未生成完整结果；请查看本机 data/cache/pdf2zh/'+jid+'/worker.log')
        root=folder(job['paper_id'])/'translations';root.mkdir(exist_ok=True)
        stage=root/('.pdf2zh-'+jid);stage.mkdir(exist_ok=True)
        for key,name in (('mono','translated.pdf'),('dual','bilingual.pdf')):
            path=Path(finish[key]).resolve()
            if not path.is_relative_to(output.resolve()) or not path.is_file():raise RuntimeError('PDF2ZH 输出路径或文件无效')
            with pymupdf.open(path) as pdf:
                if len(pdf)<1:raise RuntimeError('PDF2ZH 输出为空')
                expected=tasks.paper_row(job['paper_id'])['pages']*(2 if key=='dual' else 1)
                if len(pdf)!=expected:raise RuntimeError('PDF2ZH 输出页数与原文映射不一致，未发布译本')
                if key=='mono':
                    import re
                    if not any(re.search('[\u4e00-\u9fff]',pdf[n-1].get_text()) for n in job['pages']):
                        raise RuntimeError('PDF2ZH 所选页面未检测到中文译文，未发布结果')
            shutil.copyfile(path,stage/name)
        metadata={**provenance(job),'versions':{**options.get('versions',{}),**finish['versions']},'seconds':finish['seconds'],
                  'mapping':[{'source_page':n,'translated_start':n,'bilingual_original':2*n-1,
                              'bilingual_translated':2*n} for n in job['pages']],
                  'pause_supported':False,'resume_supported':False,'table_text_translation':False}
        write_json(stage/'metadata.json',metadata)
        with LOCK:
            if tasks.job_row(jid)['status']=='cancelled':return
            publish(stage,root/'pdf2zh')
            with db() as c:c.execute('UPDATE jobs SET completed=100 WHERE id=?',(jid,))
            tasks.set_status(jid,'completed');sync_meta(job['paper_id'])
    except Exception as e:
        if tasks.job_row(jid)['status']!='cancelled':
            tasks.set_status(jid,'failed',str(e) if isinstance(e,RuntimeError) else 'PDF2ZH 执行失败，请检查独立环境及本机日志')
    finally:
        if p and p.poll() is None:cancel(jid)
        with PROCESS_LOCK:PROCESSES.pop(jid,None)
        if stage and stage.exists():shutil.rmtree(stage)
        with tasks.THREAD_LOCK:tasks.THREADS.pop(jid,None)

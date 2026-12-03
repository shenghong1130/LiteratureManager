"""LLM output adapter. Legacy imported PDFs remain untouched."""
import json
import shutil
from pathlib import Path
from ....core import db, folder, now, paper_row, write_json, atomic_text
from ....pdf_service import generate_pdf


def provenance(job):
    paper=paper_row(job['paper_id'])
    return {'engine':job['engine'],'provider':job['options']['provider'],'model':job['options']['model'],
            'application_version':'1.0.0','versions':job['options'].get('versions',{}),'created_at':now(),'source_sha256':paper['hash'],
            'pages':job['pages'],'paragraph_ids':job['options'].get('paragraph_ids',[]),'job_id':job['id']}


def publish(stage, target):
    """Swap complete editions; rollback if publication fails."""
    previous=target.with_name(target.name+'.previous')
    if previous.exists():shutil.rmtree(previous)
    if target.exists():target.rename(previous)
    try:stage.rename(target)
    except Exception:
        if previous.exists():previous.rename(target)
        raise
    if previous.exists():shutil.rmtree(previous)


def export_result(job):
    root=folder(job['paper_id'])/'translations';root.mkdir(exist_ok=True)
    stage=root/('.llm-'+job['id']);stage.mkdir(exist_ok=True)
    with db() as c:
        chunks=[dict(r) for r in c.execute('SELECT * FROM chunks WHERE job_id=? ORDER BY rowid',(job['id'],))]
    document={**provenance(job),'version':2,'paper_id':job['paper_id'],
              'title':paper_row(job['paper_id'])['title'],'pages':[],
              'warning':'自动译文需人工核对；每组译文后附对应原始页面，保留公式和图表。'}
    try:
        for page in job['pages']:
            parts=[{k:v for k,v in x.items() if k!='job_id'} for x in chunks if x['source_page']==page]
            for x in parts:x['bbox']=json.loads(x['bbox'])
            document['pages'].append({'page':page,'chunks':parts})
        document['mapping']=generate_pdf(job['paper_id'],document,stage/'translated.pdf')
        md='# '+document['title']+'\n\n'+document['warning']+'\n\n'
        for p in document['pages']:md+=f"## 原文第 {p['page']} 页\n\n"+'\n\n'.join(x['translated'] for x in p['chunks'])+'\n\n'
        atomic_text(stage/'translated.md',md)
        write_json(stage/'translation.json',document)
        write_json(stage/'metadata.json',{**provenance(job),'mapping':document['mapping']})
        publish(stage,root/'llm')
    finally:
        if stage.exists():shutil.rmtree(stage)

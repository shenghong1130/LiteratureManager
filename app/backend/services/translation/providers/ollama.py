"""Native Ollama API; explicit non-thinking, CPU-friendly bounded requests."""
import re
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException


def validate(s, probe=False):
    base=s.get('api_base','')
    u=urlsplit(base)
    if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.query or u.fragment:
        raise HTTPException(400,'Ollama 地址必须是本机 http 回环地址')
    if not s.get('model'):raise HTTPException(400,'请选择 Ollama 模型')
    if probe:
        try:
            with httpx.Client(timeout=5,trust_env=False) as c:
                r=c.get(base.rstrip('/')+'/api/tags');r.raise_for_status()
                version=c.get(base.rstrip('/')+'/api/version').json().get('version')
            names=[m['name'] for m in r.json()['models']]
            if s['model'] not in names:raise HTTPException(400,'Ollama 尚未安装所选模型，请先下载模型')
            return {'ollama_version':version,'model_digest':next(m['digest'] for m in r.json()['models'] if m['name']==s['model'])}
        except HTTPException:raise
        except Exception:raise HTTPException(400,'无法连接本机 Ollama，请先启动服务')


def complete(s,messages,client):
    r=client.post(s['api_base'].rstrip('/')+'/api/chat',json={
        'model':s['model'],'messages':messages,'stream':False,'think':False,'keep_alive':'5m',
        'options':{'temperature':0,'presence_penalty':0,'use_mmap':True,'num_ctx':4096,'num_predict':3072,'num_thread':4,'num_batch':32}})
    if r.status_code>=400:raise RuntimeError(f'Ollama 请求失败 HTTP {r.status_code}')
    data=r.json()
    if data.get('done_reason')=='length':raise RuntimeError('Ollama 输出达到长度限制，请缩短段落后重试')
    result=data.get('message',{}).get('content','')
    result=re.sub(r'<think>.*?</think>','',result,flags=re.S).strip()
    if not result:raise RuntimeError('Ollama 返回空译文')
    return result


def models(base):
    validate({'api_base':base,'model':'probe'})
    with httpx.Client(timeout=10,trust_env=False) as c:
        r=c.get(base.rstrip('/')+'/api/tags');r.raise_for_status()
        version=c.get(base.rstrip('/')+'/api/version').json().get('version')
    return {'version':version,'models':[{'name':m['name'],'size':m['size'],'details':m.get('details',{})} for m in r.json()['models']]}

"""Public health check documented by PDF2ZH 2.10.2's official translator.

No document content is sent. Fail closed; never choose a paid provider.
"""
from concurrent.futures import ThreadPoolExecutor
import httpx

ENDPOINTS=('https://api1.pdf2zh-next.com/chatproxy','https://api2.pdf2zh-next.com/chatproxy')


def health():
    def check(url):
        try:
            with httpx.Client(timeout=7,trust_env=False) as c:r=c.post(url+'/check')
            return {'endpoint':url,'available':r.status_code==200 and r.json().get('status')=='ok','http_status':r.status_code}
        except ValueError:return {'endpoint':url,'available':False,'http_status':r.status_code}
        except httpx.HTTPError as exc:
            return {'endpoint':url,'available':False,'error':'TLS 证书校验失败' if 'CERTIFICATE_VERIFY_FAILED' in str(exc) else '连接失败'}
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,ENDPOINTS))
    return {'available':any(x['available'] for x in results),'endpoints':results}


def require_available():
    result=health()
    if not result['available']:
        detail='；'.join(x['endpoint'].split('/')[2]+': '+str(x.get('http_status',x.get('error'))) for x in result['endpoints'])
        raise RuntimeError('SiliconFlowFree 免费服务不可用（'+detail+'）；可手动新建 Ollama 本地任务，不会自动切换服务')

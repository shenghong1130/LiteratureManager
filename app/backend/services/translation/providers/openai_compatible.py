"""Explicitly selected external provider; never an automatic fallback."""
def complete(s,messages,client):
    r=client.post(s['api_base'].rstrip('/')+'/chat/completions',headers={'Authorization':'Bearer '+s['api_key']},
                  json={'model':s['model'],'messages':messages,'temperature':0.1})
    if r.status_code>=400:raise RuntimeError(f'API 请求失败 HTTP {r.status_code}')
    try:result=r.json()['choices'][0]['message']['content']
    except (KeyError,IndexError,ValueError,TypeError):raise RuntimeError('API 返回格式无效，需要 OpenAI-compatible chat/completions')
    if not isinstance(result,str) or not result.strip():raise RuntimeError('API 返回空译文')
    return result.strip()

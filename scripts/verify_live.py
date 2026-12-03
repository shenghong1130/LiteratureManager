"""Read-only checks or explicitly marked self-authored sample progress setup."""
import hashlib
import json
import sys
from pathlib import Path
import httpx
from app.backend.core import ROOT

with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=60) as c:
    papers=c.get('/api/papers').json()
    sample=next(p for p in papers if p['doi']=='10.12345/lm.self-authored.acceptance')
    pid=sample['id']
    path=ROOT/'data/library'/pid/'original.pdf'
    fingerprint=hashlib.sha256(path.read_bytes()).hexdigest()
    state=ROOT/'tmp/live-restart-check.json'
    if '--prepare' in sys.argv:
        c.put(f'/api/papers/{pid}/progress',json={'page':2}).raise_for_status()
        result={'id':pid,'hash':fingerprint,'page':2}
        state.write_text(json.dumps(result),encoding='utf-8')
    else:
        expected=json.loads(state.read_text('utf-8'))
        assert sample['page']==expected['page'] and fingerprint==expected['hash'] and pid==expected['id']
        assert sample['has_translation'] and sample['folder_ids'] and sample['favorite']
        assert '人工' in c.get(f'/api/papers/{pid}/documents/notes').json()['content']
        assert c.get(f'/api/papers/{pid}/files/original.pdf').headers['content-type']=='application/pdf'
        assert c.get(f'/api/papers/{pid}/files/translated.pdf').status_code==200
        result={'restart_persistence':'passed','sample_id':pid,'original_hash_unchanged':True}
    print(json.dumps(result,ensure_ascii=False))

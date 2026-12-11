from app.backend.core import folder
from tests.fixtures import create_paper
from tests.test_system import upload


def test_paper_figures_are_scoped_and_svg_is_sandboxed(client,tmp_path,request):
    pid=upload(client,create_paper(tmp_path/'配图.pdf',doi='10.12345/lm.figures'))['id']
    request.addfinalizer(lambda:client.delete(f'/api/papers/{pid}?confirm={pid}'))
    p=folder(pid)/'figures';p.mkdir()
    (p/'architecture.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><text x="0" y="20">FPGA</text></svg>',encoding='utf-8')
    response=client.get(f'/api/papers/{pid}/figures/architecture.svg')
    assert response.status_code==200 and response.headers['content-type'].startswith('image/svg+xml')
    assert 'sandbox' in response.headers['content-security-policy']
    assert response.headers['x-content-type-options']=='nosniff'
    (p/'private.txt').write_text('not an image',encoding='utf-8')
    for name in ('private.txt','%2e%2e%2foriginal.pdf','..%5coriginal.pdf','D%3A%2fsecret.png','sub/%2e%2e/original.pdf'):
        assert client.get(f'/api/papers/{pid}/figures/{name}').status_code==404
    assert client.get('/api/papers/'+'0'*32+'/figures/architecture.svg').status_code==404

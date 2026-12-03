"""Self-authored sample and human-written Chinese counterpart; does not invoke or imitate an LLM."""
import json
from pathlib import Path
import httpx
import pymupdf as fitz
from tests.fixtures import create_paper
from app.backend.core import ROOT

def main():
    target=ROOT/'doc/验收样本'
    target.mkdir(exist_ok=True)
    english=create_paper(target/'self-authored-research.pdf',doi='10.12345/lm.self-authored.acceptance')
    chinese=target/'人工中文对照.pdf'
    if not chinese.exists():
        d=fitz.open()
        p=d.new_page(width=595,height=842)
        p.insert_htmlbox(fitz.Rect(45,45,550,780),'''<div lang="zh-Hans"><h1>跨语言阅读：本地科研文献工作流</h1><p>林晨、王梅 · 自行编写的验收文档 · 2026</p><p><b>人工编写中文对照，非 API 翻译结果</b></p><h2>摘要</h2><p>本文档用于验证本地文献管理器。原文包含双栏文字、公式和矢量图形，未使用第三方受版权保护的论文。</p><h2>1 引言</h2><p>本地文献库让研究资料随时可读。神经网络可以使用注意力机制 [1]。</p><p>每个段落都有稳定标识符和原始页码。此段用于验证排版解析与翻译检查点。</p><h2>2 方法</h2><p>先阅读左栏，再阅读右栏。本实验保持原始文献文件不变。准确率以百分比表示 [2]。</p><p>每个段落都保留页面引用和位置映射。</p><h2>公式与图示</h2><p>E = mc^2</p><p>Accuracy = 95.2% [1, 2]</p><p>请参阅英文原始页上的矢量图。应用生成的正式中文译文会附带对应原始页。</p><hr/><p>本页为人工编写验收样本，不代表发表的研究结论。</p></div>''',css='body {font-family: sans-serif; font-size: 12px; line-height:1.7} h1{font-size:22px;color:#315c49} h2{font-size:16px;color:#315c49}')
        p=d.new_page(width=595,height=842)
        p.insert_htmlbox(fitz.Rect(45,45,550,780),'''<div lang="zh-Hans"><h1>3 结果与讨论</h1><p>工作流保存阅读进度、Markdown 笔记和可独立访问的 PDF 文件。重启服务后仍应保留每条记录。</p><p>这是一份自动生成的验收文档，不是真实发表的研究论文。中文内容为人工编写，非模型翻译。</p><h2>参考文献</h2><p>[1] 自编引用标记。</p><p>[2] 另一个验收引用标记。</p></div>''',css='body{font-family:sans-serif;font-size:13px;line-height:1.9} h1{color:#315c49}')
        d.set_metadata({'title':'人工中文对照 · 自编验收样本','author':'LiteratureManager acceptance fixture'})
        d.subset_fonts();d.save(chinese);d.close()
    import sys
    if '--files-only' in sys.argv:
        print(target)
        return
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=60) as c:
        all_folders=c.get('/api/folders').json()
        parent=next((f for f in all_folders if f['name']=='验收样本（自编）'),None)
        if not parent:parent=c.post('/api/folders',json={'name':'验收样本（自编）'}).json()
        child=next((f for f in all_folders if f['parent_id']==parent['id']),None)
        if not child:child=c.post('/api/folders',json={'name':'双语阅读与笔记','parent_id':parent['id']}).json()
        with english.open('rb') as f:result=c.post('/api/papers/import',files={'files':('self-authored-research.pdf',f,'application/pdf')},data={'folder_id':child['id']}).json()[0]
        pid=result['id']
        c.patch('/api/papers/'+pid,json={'favorite':True,'keywords':'自编验收样本; 双栏; bilingual; neural network; 人工对照'})
        with chinese.open('rb') as f:c.post('/api/papers/'+pid+'/chinese',files={'file':('人工中文对照.pdf',f,'application/pdf')}).raise_for_status()
        notes='''# 阅读笔记\n\n> 这是自编验收样本，中文为人工编写，未调用真实 LLM。\n\n- 已验证 PDF 双栏文字与矢量图形。\n- 原始文件独立保存，可导出。\n- 可使用页码同步查看已有中文对照。\n\n## 下一步\n\n配置自己的 API 后，用一篇授权短论文检查实际翻译质量。\n'''
        c.put(f'/api/papers/{pid}/documents/notes',json={'content':notes}).raise_for_status()
        print(json.dumps({'paper_id':pid,'sample':str(target)},ensure_ascii=False))

if __name__=='__main__':main()

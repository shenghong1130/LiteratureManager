"""Heuristic layout extraction and CJK PDF export; original pages preserve visual content."""
import hashlib
import re
from pathlib import Path
import pymupdf as fitz
from .core import DATA, folder, write_json

def normalize_doi(value):
    value = re.sub(r'^https?://(?:dx\.)?doi\.org/|^doi:\s*', '', value.strip(), flags=re.I)
    return value.rstrip('.,;').lower()

def metadata(path, filename):
    with fitz.open(path) as doc:
        if doc.is_encrypted:
            raise ValueError('暂不支持加密 PDF，请先解除密码')
        if len(doc) < 1:
            raise ValueError('PDF 没有页面')
        text = '\n'.join(p.get_text() for p in list(doc)[:3])
        meta = doc.metadata or {}
        title = (meta.get('title') or '').strip()
        if not title or title.lower() in ['untitled', 'microsoft word']:
            blocks = doc[0].get_text('dict')['blocks']
            lines = [(sum(s['size'] * len(s['text']) for s in l['spans']) / max(1, sum(len(s['text']) for s in l['spans'])), ''.join(s['text'] for s in l['spans']).strip())
                     for b in blocks if 'lines' in b for l in b['lines'] if l['bbox'][1] < doc[0].rect.height * .5]
            candidates = [x for x in lines if len(x[1]) > 6]
            if candidates:
                largest = max(x[0] for x in candidates)
                title = ' '.join(x[1] for x in candidates if x[0] >= largest * .94)
        doi = re.search(r'10\.\d{4,9}/[^\s<>"\[\]]+', text, re.I)
        year = re.search(r'\b(19\d{2}|20\d{2})\b', text)
        authors = meta.get('author', '')
        if not authors and title:
            lines = [s.strip() for s in doc[0].get_text().splitlines() if s.strip()]
            for i, line in enumerate(lines[:-1]):
                if line in title and re.search(r'[A-Za-z]', lines[i+1]):
                    guess = lines[i+1]
                    if len(guess) < 180 and not guess.lower().startswith(('abstract','introduction','doi','http')):
                        authors = guess
                        break
        return {'title': (title or Path(filename).stem)[:1000], 'authors': authors[:1000],
                'year': year[0] if year else '', 'doi': normalize_doi(doi[0]) if doi else '',
                'keywords': meta.get('keywords', ''), 'pages': len(doc)}

def extract(pid):
    path = folder(pid) / 'original.pdf'
    cache = DATA / 'cache' / f'{pid}-extraction.json'
    if cache.exists():
        import json
        return json.loads(cache.read_text('utf-8'))
    pages, section = [], ''
    with fitz.open(path) as doc:
        for n, page in enumerate(doc, 1):
            raw = page.get_text('dict')['blocks']
            blocks = [b for b in raw if b['type'] == 0 and any(s['text'].strip() for l in b['lines'] for s in l['spans'])]
            mid = page.rect.width / 2
            left = [b for b in blocks if b['bbox'][2] <= mid + 12]
            right = [b for b in blocks if b['bbox'][0] >= mid - 12]
            two = len(left) >= 2 and len(right) >= 2
            # Full-width headings delimit vertical bands; read left column then right in each band.
            if two:
                spanning = sorted([b for b in blocks if b not in left and b not in right], key=lambda b:b['bbox'][1])
                ordered, pending = [], left + right
                for wide in spanning:
                    band = [b for b in pending if b['bbox'][1] < wide['bbox'][1]]
                    ordered += sorted(band, key=lambda b:(0 if b['bbox'][0] < mid else 1, b['bbox'][1]))
                    pending = [b for b in pending if b not in band]
                    ordered.append(wide)
                ordered += sorted(pending, key=lambda b:(0 if b['bbox'][0] < mid else 1, b['bbox'][1]))
            else:
                ordered = sorted(blocks, key=lambda b:(b['bbox'][1], b['bbox'][0]))
            chunks = []
            for b in ordered:
                text = '\n'.join(''.join(s['text'] for s in l['spans']) for l in b['lines']).strip()
                text = re.sub(r'([a-z])-\n([a-z])', r'\1\2', text)
                if len(text) < 120 and (re.match(r'^(\d+(\.\d+)*\s+\w|Abstract|Introduction|Conclusion|References)', text, re.I)):
                    section = text
                # Prefer paragraphs and sentence boundaries. Even long tables cannot exceed 2800 chars.
                parts = re.split(r'\n\s*\n', text)
                for part in parts:
                    while part:
                        cut = len(part) if len(part) <= 2800 else max(part.rfind('. ', 1000, 2800)+1, part.rfind('\n', 1000, 2800), 1000)
                        value, part = part[:cut].strip(), part[cut:].strip()
                        if value:
                            chunks.append({'id': f'p{n}-b{len(chunks)+1}', 'source_page': n, 'source': value,
                                           'section': section, 'bbox': list(b['bbox'])})
            pages.append({'page': n, 'width': page.rect.width, 'height': page.rect.height, 'two_columns': two, 'chunks': chunks,
                          'warning': '无可提取文本；V1 不含 OCR' if not chunks else ''})
    result = {'version': 1, 'paper_id': pid, 'pages': pages}
    write_json(cache, result)
    return result

def generate_pdf(pid, document, target=None):
    """Embed CJK font and append exact source pages to retain equations, figures and tables."""
    target = Path(target or folder(pid) / 'translated.pdf')
    output = fitz.open()
    original = fitz.open(folder(pid) / 'original.pdf')
    font = fitz.Font('cjk')
    mapping = []
    def new_page(source):
        p = output.new_page(width=595, height=842)
        p.insert_text((42, 27), f'LiteratureManager | Source page {source}', fontsize=9, color=(.35,.4,.5))
        return p
    for source in document['pages']:
        start = len(output) + 1
        p = new_page(source['page'])
        y = 55
        paragraph_map = []
        for chunk in source['chunks']:
            lines, current = [], ''
            for char in chunk.get('translated', ''):
                if char == '\n' or font.text_length(current + char, fontsize=11) > 505:
                    lines.append(current)
                    current = '' if char == '\n' else char
                else:
                    current += char
            lines.append(current)
            anchor = len(output)
            for line in lines:
                if y > 786:
                    p, y = new_page(source['page']), 55
                tw = fitz.TextWriter(p.rect)
                tw.append((44, y), line, font=font, fontsize=11)
                tw.write_text(p)
                y += 18
            paragraph_map.append({'id': chunk['id'], 'translated_page': anchor, 'source_page': source['page']})
            y += 10
        # The original source page remains vector readable, including formulas and graphics.
        original_page = len(output) + 1
        output.insert_pdf(original, from_page=source['page']-1, to_page=source['page']-1)
        mapping.append({'source_page': source['page'], 'translated_start': start, 'translated_end': original_page-1,
                        'source_appendix_page': original_page, 'paragraphs': paragraph_map})
    output.set_metadata({'title': '中文译文 · ' + document.get('title', ''), 'producer':'LiteratureManager V1.0'})
    output.subset_fonts()
    tmp = target.with_suffix('.tmp.pdf')
    output.save(tmp, garbage=4, deflate=True)
    output.close()
    original.close()
    tmp.replace(target)
    return mapping

"""Read-only Zotero snapshot -> idempotent, copy-only LiteratureManager migration.

Run with the project's Python. Default is dry-run; --apply requires the server stopped
and creates a LiteratureManager backup before writing. No downloads or source writes.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing, contextmanager
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import socket
import sqlite3
import sys
from urllib.parse import unquote, urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymupdf as fitz
from fastapi import UploadFile
from app.backend.core import DATA, atomic_text, db, folder, init, now, paper_row, sync_meta, write_json
from app.backend.main import FolderInput, PaperEdit, edit_paper, import_pdf, new_folder
from app.backend.pdf_service import metadata, normalize_doi

SCHEMA = '''CREATE TABLE IF NOT EXISTS zotero_mappings(
 source_id TEXT NOT NULL, library_id INTEGER NOT NULL, kind TEXT NOT NULL,
 source_key TEXT NOT NULL, target_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
 managed TEXT NOT NULL DEFAULT '{}', PRIMARY KEY(source_id,library_id,kind,source_key));'''

def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

@contextmanager
def source_snapshot(path):
    """SQLite backup API includes committed WAL data and gives one consistent snapshot."""
    path = Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=30)) as source, closing(sqlite3.connect(':memory:')) as snapshot:
        source.execute('PRAGMA query_only=ON')
        source.backup(snapshot)
        snapshot.row_factory = sqlite3.Row
        snapshot.execute('PRAGMA query_only=ON')
        yield snapshot

def rows(c, table):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?", (table,)).fetchone():
        return []
    return [dict(r) for r in c.execute('SELECT * FROM '+table)]

def attachment_path(root, item, linked_base=None):
    value = item.get('path') or ''
    if value.startswith('storage:'):
        key = str(item['key'])
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key):
            return None
        relative = PureWindowsPath(value[8:])
        if relative.is_absolute() or relative.drive or '..' in relative.parts:
            return None
        base = (root/'storage'/key).resolve()
        target = base.joinpath(*relative.parts).resolve()
        return target if target.is_relative_to(base) else None
    if value.startswith('attachments:'):
        if linked_base is None:
            return None
        relative = PureWindowsPath(value[12:])
        if relative.is_absolute() or relative.drive or '..' in relative.parts:
            return None
        base = Path(linked_base).resolve()
        target = base.joinpath(*relative.parts).resolve()
        return target if target.is_relative_to(base) else None
    if value.startswith('file:'):
        parsed = urlsplit(value)
        if parsed.netloc and parsed.netloc.lower() != 'localhost':
            return None
        value = unquote(parsed.path)
        if re.match(r'^/[A-Za-z]:/', value):
            value = value[1:]
    candidate = Path(value)
    return candidate.resolve() if value and candidate.is_absolute() else None

class NoteMarkdown(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links, self.hidden = [], [], 0
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('script','style'):
            self.hidden += 1
        elif not self.hidden:
            if re.fullmatch(r'h[1-6]',tag): self.parts.append('\n\n'+'#'*int(tag[1])+' ')
            elif tag in ('div','p','ul','ol','blockquote','tr'): self.parts.append('\n\n')
            elif tag == 'br': self.parts.append('\n')
            elif tag == 'li': self.parts.append('\n- ')
            elif tag in ('b','strong'): self.parts.append('**')
            elif tag in ('i','em'): self.parts.append('*')
            elif tag == 'a': self.links.append(attrs.get('href','')); self.parts.append('[')
            elif tag == 'img': self.parts.append(attrs.get('alt','[笔记图片，见原始 Zotero HTML]'))
            elif tag in ('td','th'): self.parts.append(' | ')
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.hidden = max(0,self.hidden-1)
        elif not self.hidden:
            if tag in ('b','strong'): self.parts.append('**')
            elif tag in ('i','em'): self.parts.append('*')
            elif tag == 'a' and self.links: self.parts.append(']('+self.links.pop()+')')
            elif tag in ('p','div','li','tr') or re.fullmatch(r'h[1-6]',tag): self.parts.append('\n')
    def handle_data(self,data):
        if not self.hidden: self.parts.append(data)

def html_to_markdown(value):
    parser=NoteMarkdown();parser.feed(value or '');parser.close()
    return re.sub(r'\n{3,}','\n\n',''.join(parser.parts)).strip()

def confirmed_chinese(attachment, explicitly_selected):
    if attachment['key'] in explicitly_selected:
        return attachment.get('valid_pdf',False)
    label = attachment.get('fields',{}).get('title','')+' '+Path(attachment.get('path') or '').name
    explicit = re.search(r'译文|中文翻译|中文译本|中文译文|translated|chinese[ _-]*translation', label, re.I)
    if not explicit or not attachment.get('valid_pdf'):
        return False
    with fitz.open(attachment['resolved_path']) as doc:
        text=''.join(doc[n].get_text() for n in range(min(3,len(doc))))
    meaningful=re.sub(r'\s','',text)
    chinese=len(re.findall(r'[\u3400-\u9fff]',text))
    return chinese >= 30 and chinese/max(1,len(meaningful)) >= .15

def read_source(root, linked_base=None, chinese_keys=()):
    root=Path(root).resolve(strict=True)
    sid=fingerprint(str((root/'zotero.sqlite').resolve()).casefold())[:20]
    with source_snapshot(root/'zotero.sqlite') as c:
        all_items={x['itemID']:x for x in rows(c,'items')}
        deleted={x['itemID'] for x in rows(c,'deletedItems')}
        types={x['itemTypeID']:x['typeName'] for x in rows(c,'itemTypes')}
        field_names={x['fieldID']:x['fieldName'] for x in rows(c,'fields')}
        field_names.update({x['fieldID']:x['fieldName'] for x in rows(c,'fieldsCombined')})
        values={x['valueID']:x['value'] for x in rows(c,'itemDataValues')}
        fields=defaultdict(dict)
        for x in rows(c,'itemData'):
            fields[x['itemID']][field_names.get(x['fieldID'],str(x['fieldID']))]=values[x['valueID']]
        creators={x['creatorID']:x for x in rows(c,'creators')}
        roles={x['creatorTypeID']:x['creatorType'] for x in rows(c,'creatorTypes')}
        authors=defaultdict(list)
        for x in sorted(rows(c,'itemCreators'),key=lambda x:x['orderIndex']):
            authors[x['itemID']].append({**creators[x['creatorID']], 'creatorType':roles.get(x['creatorTypeID'],str(x['creatorTypeID'])), 'orderIndex':x['orderIndex']})
        tags_by_id={x['tagID']:x['name'] for x in rows(c,'tags')}
        tags=defaultdict(list)
        for x in rows(c,'itemTags'):
            tags[x['itemID']].append({'tag':tags_by_id[x['tagID']], 'type':x.get('type',0)})
        notes, attachments, annotations=defaultdict(list),defaultdict(list),defaultdict(list)
        children={}
        for table,bucket in [('itemNotes',notes),('itemAttachments',attachments),('itemAnnotations',annotations)]:
            for x in rows(c,table):
                if x['itemID'] in deleted or x['itemID'] not in all_items: continue
                full={**all_items[x['itemID']],**x,'fields':fields[x['itemID']], 'tags':tags[x['itemID']]}
                children[x['itemID']]=x.get('parentItemID')
                bucket[x.get('parentItemID')].append(full)
        trash_collections={x['collectionID'] for x in rows(c,'deletedCollections')}
        collections={x['collectionID']:x for x in rows(c,'collections') if x['collectionID'] not in trash_collections}
        for _ in range(len(collections)+1):
            invalid=[key for key,x in collections.items() if x.get('parentCollectionID') and x['parentCollectionID'] not in collections]
            if not invalid:break
            for key in invalid:collections.pop(key)
        memberships=defaultdict(set)
        for x in rows(c,'collectionItems'):
            if x['collectionID'] not in collections:continue
            iid=x['itemID'];seen=set()
            while iid in children and children[iid]:
                if iid in seen:raise ValueError('Zotero 子条目包含循环关系')
                seen.add(iid);iid=children[iid]
            memberships[iid].add(x['collectionID'])
        relations=defaultdict(list)
        for x in rows(c,'itemRelations'): relations[x['itemID']].append(x)
        candidates=[(i,types[x['itemTypeID']]) for i,x in all_items.items() if i not in deleted and types[x['itemTypeID']] not in ('attachment','note','annotation')]
        # Standalone PDFs are real Zotero items, not invented bibliographic records.
        for attachment in attachments[None]:
            if attachment['itemID'] not in deleted and (attachment.get('contentType')=='application/pdf' or str(attachment.get('path','')).lower().endswith('.pdf')):
                candidates.append((attachment['itemID'],'attachment'))
        items=[]
        for iid,kind in sorted(candidates):
            item={**all_items[iid], 'item_type':kind,'fields':fields[iid], 'creators':authors[iid], 'tags':tags[iid],
                  'notes':notes[iid], 'collections':sorted(memberships[iid]), 'relations':relations[iid], 'attachments':[]}
            candidates_attachments = ([next(a for a in attachments[None] if a['itemID']==iid)] if kind=='attachment' else attachments[iid])
            for raw in sorted(candidates_attachments,key=lambda a:a['itemID']):
                a={**raw,'annotations':annotations[raw['itemID']]}
                path=attachment_path(root,a,linked_base)
                a['resolved_path']=str(path) if path else None
                a['available']=bool(path and path.is_file())
                a['sha256']=sha256(path) if a['available'] else None
                a['is_pdf']=a.get('contentType')=='application/pdf' or bool(path and path.suffix.lower()=='.pdf') or str(a.get('path','')).lower().endswith('.pdf')
                a['valid_pdf']=False
                if a['available'] and a['is_pdf']:
                    try:
                        a['pdf_metadata']=metadata(path,path.name);a['valid_pdf']=True
                    except Exception as exc:a['pdf_error']=str(exc)
                a['confirmed_chinese']=confirmed_chinese(a,set(chinese_keys))
                item['attachments'].append(a)
            item['primary_key']=next((a['key'] for a in item['attachments'] if a['valid_pdf'] and not a['confirmed_chinese']),None)
            item['fingerprint']=fingerprint(item)
            items.append(item)
        unattached={'notes':notes[None], 'non_pdf_attachments':[a for a in attachments[None] if a['itemID'] not in {i for i,k in candidates}],
                    'unmatched_annotations':[a for parent,aa in annotations.items() if parent not in all_items for a in aa]}
        known_keys={a['key'] for x in items for a in x['attachments']}
        if set(chinese_keys)-known_keys:raise ValueError('指定的中文附件 Key 不存在于有效文献中')
        return {'source_id':sid,'source_root':str(root),'items':items,'collections':list(collections.values()),'unattached':unattached}

def target_state():
    if not (DATA/'library.db').exists():return {'papers':{},'folders':{},'mappings':{}}
    with source_snapshot(DATA/'library.db') as c:
        return {'papers':{x['id']:x for x in rows(c,'papers')}, 'folders':{x['id']:x for x in rows(c,'folders')},
                'mappings':{(x['source_id'],x['library_id'],x['kind'],x['source_key']):x for x in rows(c,'zotero_mappings')}}

def paper_metadata(item):
    f=item['fields']; date=str(f.get('date','')); year=re.search(r'\b(?:19|20)\d{2}\b',date)
    primary=next((a for a in item['attachments'] if a['key']==item['primary_key']),None)
    names=[' '.join(p for p in (x.get('firstName',''),x.get('lastName','')) if p) for x in item['creators'] if x.get('creatorType')=='author']
    if not names:names=[' '.join(p for p in (x.get('firstName',''),x.get('lastName','')) if p) for x in item['creators']]
    title=f.get('title') or (primary or {}).get('pdf_metadata',{}).get('title') or f.get('shortTitle') or 'Zotero 条目 '+item['key']
    limits={'title':1000,'authors':1000,'year':20,'doi':500,'keywords':2000}
    data={'title':str(title), 'authors':'; '.join(names), 'year':year[0] if year else '', 'doi':normalize_doi(str(f.get('DOI',''))),
          'keywords':'; '.join(sorted({x['tag'] for x in item['tags']}))}
    return {k:v[:limits[k]] for k,v in data.items()}

def mapping_key(source, item, kind='paper'):
    return (source['source_id'], item['libraryID'],kind,item['key'])


def metadata_hash(source, item):
    # A real item without PDF or DOI still has a recoverable identity if a run
    # stops after inserting its row but before saving the migration mapping.
    return 'metadata:'+fingerprint(mapping_key(source,item))

def archive_path(pid, source, item):
    # Source UUID/hash and Zotero alphanumeric keys never become arbitrary client paths.
    if not re.fullmatch(r'[A-Za-z0-9_-]+',item['key']):raise ValueError('无效的 Zotero Key')
    return folder(pid)/'zotero'/f"{source['source_id']}-{int(item['libraryID'])}-{item['key']}.json"

def intact(pid,source,item):
    path=archive_path(pid,source,item)
    if not path.exists():return False
    try:
        saved=json.loads(path.read_text('utf-8'))
        if saved['source_item'] != item or not (folder(pid)/'notes.md').exists():return False
        for x in saved['copied_attachments']:
            target=(folder(pid)/x['relative_path']).resolve()
            if not target.is_relative_to(folder(pid).resolve()) or not target.is_file() or sha256(target)!=x['sha256']:return False
        return {x['key'] for x in saved['copied_attachments']} == {x['key'] for x in item['attachments'] if x['available']}
    except (KeyError,ValueError,OSError):return False

def plan_migration(source):
    state=target_state(); papers=dict(state['papers']); planned=[]
    stats={'source_papers':len(source['items']),'source_collections':len(source['collections']), 'pdf_attachments':0,'confirmed_chinese_pdfs':0,
           'missing_attachments':0,'papers_without_pdf':0,'notes':0,'annotations':0,'tag_assignments':0,'new_papers':0,'reused_papers':0,
           'unchanged_items':0,'updated_items':0,'new_folders':0,'reused_folders':0,'conflicts':[]}
    for item in source['items']:
        meta=paper_metadata(item);primary=next((a for a in item['attachments'] if a['key']==item['primary_key']),None)
        mapped=state['mappings'].get(mapping_key(source,item)); matches=set()
        if mapped and mapped['target_id'] in papers:matches.add(mapped['target_id'])
        for pid,p in papers.items():
            if (meta['doi'] and normalize_doi(p['doi'])==meta['doi']) or p['hash']==(primary['sha256'] if primary else metadata_hash(source,item)):matches.add(pid)
        if len(matches)>1:stats['conflicts'].append({'key':item['key'],'reason':'稳定映射、PDF 哈希与 DOI 指向不同的本地文献','targets':sorted(matches)})
        target=sorted(matches)[0] if matches else None
        if target is None:
            stats['new_papers']+=1; virtual='planned:'+str(item['libraryID'])+':'+item['key']
            papers[virtual]={**meta,'hash':primary['sha256'] if primary else metadata_hash(source,item),'id':virtual}
        else:
            stats['reused_papers']+=1
        unchanged=bool(mapped and target in state['papers'] and mapped['fingerprint']==item['fingerprint'] and intact(target,source,item))
        if unchanged:stats['unchanged_items']+=1
        elif target:stats['updated_items']+=1
        planned.append({'item':item,'target_id':target,'unchanged':unchanged})
        stats['pdf_attachments']+=sum(a['is_pdf'] for a in item['attachments'])
        stats['confirmed_chinese_pdfs']+=sum(a['confirmed_chinese'] for a in item['attachments'])
        stats['missing_attachments']+=sum(not a['available'] for a in item['attachments'])
        stats['papers_without_pdf']+=primary is None
        stats['notes']+=len(item['notes']);stats['tag_assignments']+=len(item['tags'])
        stats['annotations']+=sum(len(a['annotations']) for a in item['attachments'])
    # Simulate folder reuse in parent-first order without creating migration tables in dry-run.
    folder_ids={}; remaining={x['collectionID']:x for x in source['collections']}
    while remaining:
        ready=[x for x in remaining.values() if x.get('parentCollectionID') is None or x['parentCollectionID'] in folder_ids]
        if not ready:raise ValueError('Zotero 分类存在循环或缺失父级')
        for x in ready:
            m=state['mappings'].get(mapping_key(source,x,'folder'));parent=folder_ids.get(x.get('parentCollectionID'))
            target=m['target_id'] if m and m['target_id'] in state['folders'] else next((f['id'] for f in state['folders'].values() if f['parent_id']==parent and f['name']==x['collectionName']),None)
            stats['reused_folders' if target else 'new_folders']+=1
            folder_ids[x['collectionID']]=target or 'planned-folder:'+str(x['collectionID']);remaining.pop(x['collectionID'])
    return {'source':source,'state':state,'items':planned,'stats':stats}

def save_mapping(source,item,kind,target,finger,managed=None):
    with db() as c:
        c.execute('INSERT OR REPLACE INTO zotero_mappings VALUES(?,?,?,?,?,?,?)',(*mapping_key(source,item,kind),target,finger,json.dumps(managed or {},ensure_ascii=False)))

def safe_copy(source, target, expected):
    source,target=Path(source),Path(target)
    if target.exists():
        if sha256(target)==expected:return
        raise ValueError('目标附件已有不同内容，拒绝覆盖：'+str(target))
    target.parent.mkdir(parents=True,exist_ok=True)
    temporary=target.with_name(target.name+'.copying')
    shutil.copyfile(source,temporary)
    if sha256(temporary)!=expected or sha256(source)!=expected:
        temporary.unlink(missing_ok=True)
        raise ValueError('源附件在复制期间发生变化，请重新预检查')
    temporary.replace(target)

def make_metadata_only(source,item,meta):
    pid=uuid.uuid4().hex;folder(pid).mkdir()
    with db() as c:
        c.execute('INSERT INTO papers(id,title,authors,year,doi,keywords,hash,pages,page,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (pid,meta['title'],meta['authors'],meta['year'],meta['doi'],meta['keywords'],metadata_hash(source,item),0,0,now()))
    return pid

def readable_section(item):
    f=item['fields']; lines=['## Zotero 文献信息', '', '**标题**：'+str(f.get('title',''))]
    for key,label in [('publicationTitle','期刊'),('conferenceName','会议'),('proceedingsTitle','会议论文集'),('repository','来源 / 会议'),('url','URL'),('abstractNote','摘要'),('extra','补充信息')]:
        if f.get(key):lines += ['', '**'+label+'**：'+str(f[key])]
    if item['tags']:lines += ['', '**标签**：'+'；'.join(t['tag'] for t in item['tags'])]
    if not item['primary_key']:lines += ['', '> Zotero 中暂无可用原始 PDF；仅保留已有条目的元数据和笔记，未下载或生成论文。']
    for note in item['notes']:
        lines += ['', '---', '', '### Zotero 阅读笔记 · '+note['key'], '', html_to_markdown(note.get('note',''))]
    for a in item['attachments']:
        for annotation in a['annotations']:
            lines += ['', '### Zotero 批注 · '+annotation['key'], '', '页码：'+str(annotation.get('pageLabel','')), '', annotation.get('text') or '', '', annotation.get('comment') or '']
    return '\n'.join(lines).strip()

def merge_notes(pid,source,item,old):
    token=source['source_id']+'-'+str(item['libraryID'])+'-'+item['key']
    begin,end='<!-- zotero:'+token+' -->','<!-- /zotero:'+token+' -->'
    section=begin+'\n'+readable_section(item)+'\n'+end
    path=folder(pid)/'notes.md';text=path.read_text('utf-8') if path.exists() else ''
    start,stop=text.find(begin),text.find(end)
    conflict=False
    if start>=0 and stop>=start:
        previous=text[start:stop+len(end)]
        if previous==section:return fingerprint(section),False
        if old.get('notes_hash')==fingerprint(previous):
            text=text[:start]+section+text[stop+len(end):]
        else:
            # User edited the imported block. Keep it; newest exact source is in the JSON archive.
            conflict=True
            return old.get('notes_hash',''),conflict
    else:text=text.rstrip()+ ('\n\n' if text.strip() else '')+section+'\n'
    atomic_text(path,text)
    return fingerprint(section),conflict

def apply_migration(plan):
    if plan['stats']['conflicts']:raise ValueError('存在 DOI / 哈希 / 映射冲突，未执行迁移')
    source=plan['source'];state=target_state()
    with db() as c:c.executescript(SCHEMA)
    folder_ids={};remaining={x['collectionID']:x for x in source['collections']}
    for _ in range(len(remaining)+1):
        for x in list(remaining.values()):
            if x.get('parentCollectionID') and x['parentCollectionID'] not in folder_ids:continue
            parent=folder_ids.get(x.get('parentCollectionID'));mapped=state['mappings'].get(mapping_key(source,x,'folder'))
            current=state['folders'].get(mapped['target_id']) if mapped else None
            previous=json.loads(mapped['managed']) if mapped else {}
            if current:
                # Only refresh source-managed values; local edits remain intact.
                if current['name']==previous.get('name') and current['parent_id']==previous.get('parent_id'):
                    from app.backend.main import edit_folder
                    edit_folder(current['id'],FolderInput(name=x['collectionName'],parent_id=parent))
                fid=current['id']
            else:
                fid=next((f['id'] for f in state['folders'].values() if f['name']==x['collectionName'] and f['parent_id']==parent),None)
                if not fid:fid=new_folder(FolderInput(name=x['collectionName'],parent_id=parent))['id']
            with db() as c:current=dict(c.execute('SELECT * FROM folders WHERE id=?',(fid,)).fetchone())
            state['folders'][fid]=current;folder_ids[x['collectionID']]=fid
            # Keep the last source-managed values, so a local rename stays protected
            # over any number of later migration runs.
            managed_folder=previous if mapped and previous and (current['name']!=x['collectionName'] or current['parent_id']!=parent) else {'name':current['name'],'parent_id':current['parent_id']}
            save_mapping(source,x,'folder',fid,fingerprint(x),managed_folder)
            remaining.pop(x['collectionID'])
        if not remaining:break
    if remaining:raise ValueError('无法重建 Zotero 多级分类')
    result={'new_papers':0,'reused_papers':0,'metadata_only':0,'unchanged_items':0,'copied_attachment_entries':0,'conflicts_preserved':[]}
    for entry in plan['items']:
        item=entry['item'];meta=paper_metadata(item);key=mapping_key(source,item)
        with db() as c:
            mapped=c.execute('SELECT * FROM zotero_mappings WHERE source_id=? AND library_id=? AND kind=? AND source_key=?',key).fetchone()
            existing=c.execute('SELECT * FROM papers WHERE id=?',(mapped['target_id'],)).fetchone() if mapped else None
            primary=next((a for a in item['attachments'] if a['key']==item['primary_key']),None)
            if not existing:
                existing=c.execute("SELECT * FROM papers WHERE (doi!='' AND doi=?) OR hash=? ORDER BY created_at LIMIT 1",(meta['doi'],primary['sha256'] if primary else metadata_hash(source,item))).fetchone()
        old=json.loads(mapped['managed']) if mapped else {}
        if mapped and existing and mapped['fingerprint']==item['fingerprint'] and intact(existing['id'],source,item):
            result['unchanged_items']+=1;result['reused_papers']+=1
            # Restore missing source memberships without removing any local classifications.
            with db() as c:c.executemany('INSERT OR IGNORE INTO paper_folders VALUES(?,?)',[(existing['id'],folder_ids[f]) for f in item['collections']])
            sync_meta(existing['id']);continue
        created=existing is None
        if existing:pid=existing['id'];result['reused_papers']+=1
        elif primary:
            with open(primary['resolved_path'],'rb') as f:
                imported=import_pdf(UploadFile(file=f,filename=Path(primary['resolved_path']).name),metadata_override=meta)
            pid=imported['id'];created=imported['status']=='imported'
            result['new_papers' if created else 'reused_papers']+=1
        else:
            pid=make_metadata_only(source,item,meta);result['new_papers']+=1
        current=paper_row(pid);managed=dict(old.get('fields',{}));updates={}
        for name,value in meta.items():
            if name=='keywords':continue
            if value and (created or not current[name] or (name in managed and current[name]==managed[name])):
                updates[name]=value;managed[name]=value
            elif name in managed and current[name]!=managed[name]:managed.pop(name)
        keywords=list(dict.fromkeys([x.strip() for x in current['keywords'].split(';') if x.strip()]+[t['tag'] for t in item['tags']]))
        updates['keywords']='; '.join(keywords)[:2000]
        updates['folder_ids']=sorted(set(current['folder_ids'])|{folder_ids[f] for f in item['collections']})
        edit_paper(pid,PaperEdit(**updates))
        if primary and current['pages']==0:
            safe_copy(primary['resolved_path'],folder(pid)/'original.pdf',primary['sha256'])
            with db() as c:c.execute('UPDATE papers SET hash=?,pages=?,page=1 WHERE id=?',(primary['sha256'],primary['pdf_metadata']['pages'],pid))
        current=paper_row(pid)
        if current['pages']==0:result['metadata_only']+=1
        copied=[];by_hash={}
        if (folder(pid)/'original.pdf').exists():by_hash[sha256(folder(pid)/'original.pdf')]='original.pdf'
        if (folder(pid)/'translated.pdf').exists():by_hash[sha256(folder(pid)/'translated.pdf')]='translated.pdf'
        for a in item['attachments']:
            if not a['available']:continue
            digest=a['sha256'];relative=by_hash.get(digest)
            if not relative:
                if a['confirmed_chinese'] and current['pages']>0 and not current['has_translation']:
                    relative='translated.pdf'
                    safe_copy(a['resolved_path'],folder(pid)/relative,digest)
                    with db() as c:c.execute("UPDATE papers SET translated_source='imported' WHERE id=?",(pid,))
                    current['has_translation']=True
                else:
                    # Content-addressed additional versions/ambiguous translations, never overwrite original.
                    suffix=Path(a['resolved_path']).suffix.lower()
                    if not re.fullmatch(r'\.[a-zA-Z0-9]{1,12}',suffix):suffix='.bin'
                    relative='attachments/'+digest+suffix
                    safe_copy(a['resolved_path'],folder(pid)/relative,digest)
                by_hash[digest]=relative
            copied.append({'key':a['key'],'source_path':a['resolved_path'],'relative_path':relative,'sha256':digest,'is_pdf':a['is_pdf'],
                           'role':'original' if relative=='original.pdf' else 'chinese' if relative=='translated.pdf' else 'preserved_attachment'})
        path=archive_path(pid,source,item);path.parent.mkdir(parents=True,exist_ok=True)
        write_json(path,{'version':1,'source_id':source['source_id'],'source_root':source['source_root'],'source_item':item,
                         'collection_metadata':[x for x in source['collections'] if x['collectionID'] in item['collections']], 'copied_attachments':copied})
        notes_hash,conflict=merge_notes(pid,source,item,old)
        if conflict:result['conflicts_preserved'].append({'key':item['key'],'reason':'本地已编辑导入笔记，保留本地块；最新源笔记在 zotero JSON 中'})
        save_mapping(source,item,'paper',pid,item['fingerprint'],{'fields':managed,'notes_hash':notes_hash})
        sync_meta(pid);result['copied_attachment_entries']+=len(copied)
    if any(source['unattached'].values()):
        extra=DATA/'library'/'_zotero'/source['source_id'];extra.mkdir(parents=True,exist_ok=True)
        write_json(extra/'unattached.json',source['unattached'])
    return result

def verify_migration(source):
    state=target_state();checked=set();count=0
    for item in source['items']:
        m=state['mappings'].get(mapping_key(source,item))
        if not m or m['target_id'] not in state['papers']:raise ValueError('迁移映射缺失：'+item['key'])
        pid=m['target_id'];saved=json.loads(archive_path(pid,source,item).read_text('utf-8'))
        if saved['source_item']!=item:raise ValueError('源元数据 / 笔记与归档不一致：'+item['key'])
        expected={a['key'] for a in item['attachments'] if a['available']}
        if expected!={a['key'] for a in saved['copied_attachments']}:raise ValueError('附件清单不完整')
        for a in saved['copied_attachments']:
            target=(folder(pid)/a['relative_path']).resolve()
            if not target.is_relative_to(folder(pid).resolve()):raise ValueError('附件清单包含非法路径')
            if sha256(target)!=a['sha256'] or sha256(a['source_path'])!=a['sha256']:raise ValueError('附件 SHA256 验证失败：'+a['key'])
            if a['is_pdf']:checked.add((pid,a['relative_path']))
        paper=paper_row(pid)
        for fid in item['collections']:
            collection=next(x for x in source['collections'] if x['collectionID']==fid)
            mapping=state['mappings'][mapping_key(source,collection,'folder')]
            if mapping['target_id'] not in paper['folder_ids']:raise ValueError('分类关系缺失：'+item['key'])
        text=(folder(pid)/'notes.md').read_text('utf-8')
        if text.count('<!-- zotero:'+source['source_id']+'-'+str(item['libraryID'])+'-'+item['key']+' -->')!=1:raise ValueError('笔记块重复或缺失')
        count+=len(item['notes'])
    return {'verified_items':len(source['items']),'verified_unique_pdf_files':len(checked),'verified_notes':count,'verified_collections':len(source['collections'])}

@contextmanager
def migration_lock():
    DATA.mkdir(parents=True,exist_ok=True)
    with (DATA/'.zotero-migration.lock').open('a+b') as handle:
        handle.seek(0,2)
        if not handle.tell():handle.write(b'0');handle.flush()
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise ValueError('另一个迁移进程正在运行')
            try:yield
            finally:handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:yield
            finally:fcntl.flock(handle,fcntl.LOCK_UN)

def print_plan(plan):
    print(json.dumps(plan['stats'],ensure_ascii=False,indent=2))
    for entry in plan['items']:
        item=entry['item'];label='已有 / 无变更' if entry['unchanged'] else '合并 / 更新' if entry['target_id'] else '新增'
        print(f"[{label}] {item['key']} | {item['fields'].get('title','')} | PDF={sum(a['valid_pdf'] for a in item['attachments'])} | 笔记={len(item['notes'])}")
        for a in item['attachments']:
            if not a['available'] or a.get('pdf_error'):print('  附件需关注：',a['key'],a.get('path'),a.get('pdf_error','文件不存在或链接无法解析'))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path('D:/data/Zotero'),help='Zotero 数据目录，不是软件安装目录')
    mode=parser.add_mutually_exclusive_group();mode.add_argument('--dry-run',action='store_true');mode.add_argument('--apply',action='store_true')
    parser.add_argument('--linked-base',type=Path,help='仅用于 attachments: 相对链接的已知基准目录')
    parser.add_argument('--chinese-attachment',action='append',default=[],metavar='KEY',help='由用户明确确认的中文译文附件 Key，可重复')
    args=parser.parse_args(argv)
    try:
        source_root=args.source.resolve(strict=True);target=DATA.resolve()
        if target==source_root or target.is_relative_to(source_root) or source_root.is_relative_to(target):raise ValueError('Zotero 源目录和目标数据目录不能相互包含')
        source=read_source(source_root,args.linked_base,args.chinese_attachment)
        plan=plan_migration(source);print_plan(plan)
        if plan['stats']['conflicts']:return 2
        if not args.apply:
            print('Dry-run 完成：未写入目标数据库、文献、分类或笔记。')
            return 0
        try:
            with socket.create_connection(('127.0.0.1',8000),timeout=1):pass
        except OSError:pass
        else:raise ValueError('正式迁移需要先停止 8000 端口的服务：powershell -ExecutionPolicy Bypass -File scripts/stop.ps1')
        with migration_lock():
            from app.backend.backup import backup
            if not (DATA/'library.db').exists():init()
            previous=backup();print('迁移前备份：',previous)
            init()
            result=apply_migration(plan)
            print('迁移结果：',json.dumps(result,ensure_ascii=False))
            print('逐文件验证：',json.dumps(verify_migration(source),ensure_ascii=False))
            after=plan_migration(source)['stats']
            print('重复执行预检查：',json.dumps(after,ensure_ascii=False))
            if after['new_papers'] or after['new_folders'] or after['updated_items']:raise ValueError('重复执行预检查异常，请保留迁移前备份并检查输出')
        return 0
    except Exception as exc:
        print('迁移未完成：'+str(exc),file=sys.stderr)
        return 1

if __name__=='__main__':
    raise SystemExit(main())

import {useEffect,useLayoutEffect,useRef,useState,type ReactNode,type RefObject} from 'react';
import {Button,Input,InputNumber,Select,Space,Spin,Tooltip,Alert} from 'antd';
import {LeftOutlined,RightOutlined,MinusOutlined,PlusOutlined,FullscreenOutlined,SearchOutlined} from '@ant-design/icons';
import * as pdfjs from 'pdfjs-dist';
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import 'pdfjs-dist/web/pdf_viewer.css';
import type {ReadingPosition} from './readingState';
import {locatePage} from './readingGeometry';
pdfjs.GlobalWorkerOptions.workerSrc=worker;

type Size={width:number;height:number};
type Comparison={url:string;label:string;pages:(source:number,total?:number)=>number[];text?:(source:number)=>ReactNode};
type Props={url:string;page:number;onPage:(p:number,reason?:'scroll'|'navigate'|'restore')=>void;label:string;bbox?:number[]|null;scrollRoot:RefObject<HTMLElement>;position?:ReadingPosition;onPosition?:(s:ReadingPosition)=>void;compare?:Comparison};
const loadOptions={cMapUrl:'/pdf-assets/cmaps/',cMapPacked:true,standardFontDataUrl:'/pdf-assets/standard_fonts/',wasmUrl:'/pdf-assets/wasm/'};

function usePdf(url:string|undefined){
  const [doc,setDoc]=useState<pdfjs.PDFDocumentProxy|null>(null),[sizes,setSizes]=useState<Size[]>([]),[error,setError]=useState('');
  useEffect(()=>{
    setDoc(null);setSizes([]);setError('');if(!url)return;
    let live=true;const task=pdfjs.getDocument({url,...loadOptions});
    void task.promise.then(async d=>{const dimensions:Size[]=[];for(let n=1;n<=d.numPages;n++){const p=await d.getPage(n);const v=p.getViewport({scale:1});dimensions.push({width:v.width,height:v.height});if(!live)return}if(live){setSizes(dimensions);setDoc(d)}}).catch(e=>{if(live)setError('PDF 加载失败：'+e.message)});
    return()=>{live=false;void task.destroy()};
  },[url]);return {doc,sizes,error};
}

function Sheet({doc,num,size,scale,visible,bbox,query}:{doc:pdfjs.PDFDocumentProxy;num:number;size:Size;scale:number;visible:boolean;bbox?:number[]|null;query:string}){
  const canvas=useRef<HTMLCanvasElement>(null),layer=useRef<HTMLDivElement>(null);
  const [error,setError]=useState(''),[loading,setLoading]=useState(true);
  useEffect(()=>{
    if(!visible||!canvas.current||!layer.current)return;
    let cancelled=false,render:pdfjs.RenderTask|undefined,text:pdfjs.TextLayer|undefined;setLoading(true);setError('');
    void (async()=>{
      const p=await doc.getPage(num);if(cancelled)return;
      const viewport=p.getViewport({scale});const c=canvas.current!;
      const dpr=Math.min(window.devicePixelRatio||1,2,Math.sqrt(8000000/(viewport.width*viewport.height)));
      c.width=Math.floor(viewport.width*dpr);c.height=Math.floor(viewport.height*dpr);
      c.style.width=viewport.width+'px';c.style.height=viewport.height+'px';
      render=p.render({canvas:c,canvasContext:c.getContext('2d')!,viewport,transform:dpr!==1?[dpr,0,0,dpr,0,0]:undefined});await render.promise;if(cancelled)return;
      const el=layer.current!;el.innerHTML='';el.style.setProperty('--scale-factor',String(scale));
      text=new pdfjs.TextLayer({textContentSource:await p.getTextContent(),container:el,viewport});await text.render();if(cancelled)return;
      if(query.trim())for(const s of el.querySelectorAll('span'))if(s.textContent?.toLowerCase().includes(query.trim().toLowerCase()))s.classList.add('pdf-search-hit');
      setLoading(false);
    })().catch(e=>{if(!cancelled&&e.name!=='RenderingCancelledException'){setError(e.message);setLoading(false)}});
    return()=>{cancelled=true;render?.cancel();text?.cancel()};
  },[doc,num,scale,visible,query]);
  return <div className="pdf-sheet" data-pdf-page={num} style={{width:size.width*scale,height:size.height*scale}}>
    {visible&&<><canvas ref={canvas}/><div className="textLayer" ref={layer}/>{loading&&<div className="sheet-loading"><Spin size="small"/></div>}{error&&<Alert type="error" message={error}/>}</>}
    {bbox&&<div className="paragraph-highlight" style={{left:bbox[0]*scale,top:bbox[1]*scale,width:(bbox[2]-bbox[0])*scale,height:(bbox[3]-bbox[1])*scale}}/>}
  </div>;
}

export default function PdfViewer({url,page,onPage,label,bbox,scrollRoot,position={},onPosition,compare}:Props){
  const primary=usePdf(url),secondary=usePdf(compare?.url);
  const [zoom,setZoom]=useState(position.zoom||1),[fit,setFit]=useState<ReadingPosition['fit']>(position.fit||'width');
  const [width,setWidth]=useState(700),[height,setHeight]=useState(650),[toolbarHeight,setToolbarHeight]=useState(38),[near,setNear]=useState<Set<number>>(new Set([page]));
  const [query,setQuery]=useState(''),[searchOpen,setSearchOpen]=useState(false),[searchSide,setSearchSide]=useState('original'),[searching,setSearching]=useState(false),[matches,setMatches]=useState<{page:number;snippet:string}[]>([]),[searched,setSearched]=useState(false),[full,setFull]=useState(false);
  const host=useRef<HTMLDivElement>(null),toolbar=useRef<HTMLDivElement>(null),rows=useRef(new Map<number,HTMLDivElement>()),current=useRef(page),offset=useRef(position.offset||0),initialized=useRef(false),suppress=useRef(0);
  const callbacks=useRef({onPage,onPosition});callbacks.current={onPage,onPosition};
  const controlledPage=useRef(page);
  const viewSettings=useRef({zoom,fit});viewSettings.current={zoom,fit};
  const textCache=useRef(new Map<string,string>());
  const root=()=>full?host.current:scrollRoot.current;
  const stickyHeight=()=>((full?0:38)+(toolbar.current?.offsetHeight||38));
  const targetPage=(n:number)=>Math.max(1,Math.min(primary.doc?.numPages||1,n));
  function go(n:number,fraction=0,reason:'navigate'|'restore'='navigate'){
    n=targetPage(n);const container=root(),el=rows.current.get(n);if(!container||!el)return;
    current.current=n;offset.current=fraction;suppress.current=performance.now()+180;
    container.scrollTo({top:container.scrollTop+el.getBoundingClientRect().top-container.getBoundingClientRect().top-stickyHeight()+fraction*el.offsetHeight,behavior:'auto'});
    callbacks.current.onPage(n,reason);callbacks.current.onPosition?.({page:n,offset:fraction,zoom,fit,at_top:container.scrollTop<2});
  }
  useEffect(()=>{const f=()=>setFull(document.fullscreenElement===host.current);document.addEventListener('fullscreenchange',f);return()=>document.removeEventListener('fullscreenchange',f)},[]);
  useLayoutEffect(()=>{
    const el=host.current,container=root();if(!el||!container)return;
    const resize=()=>{setWidth(el.clientWidth);setHeight(container.clientHeight);setToolbarHeight(toolbar.current?.offsetHeight||38)};
    const ob=new ResizeObserver(resize);ob.observe(el);if(container!==el)ob.observe(container);if(toolbar.current)ob.observe(toolbar.current);resize();return()=>ob.disconnect();
  },[full,scrollRoot]);
  const available=Math.max(140,(width-(compare?48:32))/(compare?2:1));
  function scale(size:Size){return fit==='custom'?zoom:fit==='page'?Math.max(.15,Math.min(available/size.width,(height-stickyHeight()-32)/size.height)):Math.max(.15,available/size.width)}
  const ready=!!primary.doc&&(!compare||!!secondary.doc);
  useEffect(()=>{
    const container=root();if(!container||!ready)return;
    const ob=new IntersectionObserver(entries=>setNear(previous=>{const next=new Set(previous);for(const e of entries){const n=Number((e.target as HTMLElement).dataset.readPage);e.isIntersecting?next.add(n):next.delete(n)}return next}),{root:container,rootMargin:'800px 0px'});
    rows.current.forEach(el=>ob.observe(el));let frame=0,timer:ReturnType<typeof setTimeout>;
    const update=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{
      if(performance.now()<suppress.current)return;
      const top=container.getBoundingClientRect().top+stickyHeight()+8;
      const position=locatePage(Array.from(rows.current,([n,el])=>({page:n,top:el.getBoundingClientRect().top,height:el.offsetHeight})),top-8);
      const chosen=position.page;offset.current=position.offset;
      if(chosen!==current.current){current.current=chosen;callbacks.current.onPage(chosen,'scroll')}
      clearTimeout(timer);timer=setTimeout(()=>callbacks.current.onPosition?.({page:chosen,offset:offset.current,...viewSettings.current,at_top:container.scrollTop<2}),120);
    })};container.addEventListener('scroll',update,{passive:true});
    return()=>{ob.disconnect();container.removeEventListener('scroll',update);cancelAnimationFrame(frame);clearTimeout(timer);if(initialized.current)callbacks.current.onPosition?.({page:current.current,offset:offset.current,...viewSettings.current,at_top:container.scrollTop<2})};
  },[ready,zoom,fit,width,height,toolbarHeight,full]);
  useLayoutEffect(()=>{
    if(!ready)return;
    if(!initialized.current){initialized.current=true;const n=position.page||page;if(position.at_top||(!position.page&&n===1)){root()?.scrollTo({top:0});return}go(n,position.offset||0,'restore');return}
    go(current.current,offset.current,'restore');
  },[ready,zoom,fit,width,height,toolbarHeight,full]);
  useEffect(()=>{if(ready&&page!==controlledPage.current){controlledPage.current=page;if(page!==current.current)go(page)}},[page,ready]);
  useEffect(()=>{if(bbox&&ready){const el=rows.current.get(page);if(el){const container=root()!;const s=scale(primary.sizes[page-1]);container.scrollTo({top:container.scrollTop+el.getBoundingClientRect().top-container.getBoundingClientRect().top-stickyHeight()+Math.max(0,bbox[1]*s-35)})}}},[bbox]);
  async function search(){
    const doc=searchSide==='translation'?secondary.doc:primary.doc;if(!doc||!query.trim())return;
    setSearching(true);setSearched(true);const found=[];
    try{for(let n=1;n<=doc.numPages;n++){const key=searchSide+':'+n;let t=textCache.current.get(key);if(t===undefined){const p=await doc.getPage(n);const text=await p.getTextContent();t=text.items.map(x=>'str'in x?x.str:'').join(' ');textCache.current.set(key,t)}const i=t.toLowerCase().indexOf(query.trim().toLowerCase());if(i>=0){const mapped=searchSide==='translation'?primary.sizes.findIndex((_,p)=>compare?.pages(p+1).includes(n))+1:n;if(mapped>0)found.push({page:mapped,snippet:t.slice(Math.max(0,i-20),i+90)})}}setMatches(found);if(found.length)go(found[0].page)}catch{setMatches([])}finally{setSearching(false)}
  }
  const currentSize=primary.sizes[Math.max(0,page-1)];const effective=currentSize?scale(currentSize):1;
  const changeZoom=(value:number)=>{setFit('custom');setZoom(Math.max(.25,Math.min(4,value)))};
  return <div className={'pdf-viewer'+(compare?' pdf-comparison':'')} ref={host}>
    <div className="pdf-toolbar" ref={toolbar}>
      <div className="pdf-controls"><span className="pdf-label">{label}{compare&&' / '+compare.label}</span><Space size={2}>
        <Button aria-label={label+'上一页'} size="small" icon={<LeftOutlined/>} disabled={page<=1} onClick={()=>go(page-1)}/>
        <InputNumber aria-label={label+'页码'} size="small" controls={false} min={1} max={primary.doc?.numPages||1} value={page} onChange={n=>n&&go(n)} style={{width:48}}/><span className="subtle">/ {primary.doc?.numPages||'—'}</span>
        <Button aria-label={label+'下一页'} size="small" icon={<RightOutlined/>} disabled={!primary.doc||page>=primary.doc.numPages} onClick={()=>go(page+1)}/>
      </Space><Select aria-label="PDF 缩放模式" size="small" value={fit} onChange={v=>setFit(v)} options={[{value:'width',label:'适应宽度'},{value:'page',label:'适应页面'},{value:'custom',label:'自定义'}]}/>
      <Button size="small" aria-label="缩小 PDF" icon={<MinusOutlined/>} onClick={()=>changeZoom(effective-.1)}/><InputNumber size="small" controls={false} aria-label="PDF 缩放比例" min={25} max={400} value={Math.round(effective*100)} onChange={n=>n&&changeZoom(n/100)} suffix="%" style={{width:72}}/><Button size="small" aria-label="放大 PDF" icon={<PlusOutlined/>} onClick={()=>changeZoom(effective+.1)}/>
      <Tooltip title="全文搜索"><Button aria-label="展开全文搜索" size="small" type={searchOpen?'primary':'default'} icon={<SearchOutlined/>} onClick={()=>setSearchOpen(!searchOpen)}/></Tooltip><Tooltip title="全屏阅读"><Button aria-label="全屏 PDF" size="small" icon={<FullscreenOutlined/>} onClick={()=>full?void document.exitFullscreen():void host.current?.requestFullscreen().catch(()=>{})}/></Tooltip></div>
      {searchOpen&&<div className="pdf-search">{compare&&<Select aria-label="搜索文档" size="small" value={searchSide} onChange={setSearchSide} options={[{value:'original',label:'原文'},{value:'translation',label:'译文'}]}/>}<Input.Search size="small" aria-label="搜索此 PDF 全文" placeholder="搜索此 PDF 全文" value={query} onChange={e=>setQuery(e.target.value)} onSearch={search} loading={searching} allowClear/>{searched&&<span>{matches.length} 页匹配</span>}{matches.length>0&&<div className="search-results">{matches.map((m,i)=><button key={i} onClick={()=>go(m.page)}>第 {m.page} 页 · {m.snippet}</button>)}</div>}</div>}
    </div>
    {(primary.error||secondary.error)&&<Alert type="error" message={primary.error||secondary.error}/>}
    {!ready&&!primary.error&&!secondary.error&&<div className="reader-loading"><Spin tip="正在读取 PDF…"/></div>}
    {ready&&<div className="pdf-pages">{primary.sizes.map((size,i)=>{
      const n=i+1,s=scale(size),visible=near.has(n),targets=(compare?.pages(n,secondary.sizes.length)||[]).filter(p=>secondary.sizes[p-1]);
      return <div className="pdf-spread" key={n} data-read-page={n} ref={el=>{el?rows.current.set(n,el):rows.current.delete(n)}}>
        <div className="pdf-page-column"><div className="page-caption">{label} · {n}</div><Sheet doc={primary.doc!} num={n} size={size} scale={s} visible={visible} bbox={n===page?bbox:null} query={query}/></div>
        {compare&&<div className="pdf-page-column"><div className="page-caption">{compare.label} · 对应原文 {n}</div>{compare.text?<div className="paired-paragraphs" style={{minHeight:size.height*s,width:available}}>{visible&&compare.text(n)}</div>:targets.length?targets.map(p=><Sheet key={p} doc={secondary.doc!} num={p} size={secondary.sizes[p-1]} scale={scale(secondary.sizes[p-1])} visible={visible} query={query}/>):<div className="page-untranslated" style={{minHeight:size.height*s,width:available}}>此页暂无译文或页码映射；请在中文翻译中独立阅读</div>}</div>}
      </div>;
    })}</div>}
  </div>;
}

import {useEffect,useRef,useState} from 'react';
import {Button,Input,InputNumber,Space,Spin,Tooltip,Alert} from 'antd';
import {LeftOutlined,RightOutlined,MinusOutlined,PlusOutlined,FullscreenOutlined,SearchOutlined} from '@ant-design/icons';
import * as pdfjs from 'pdfjs-dist';
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import 'pdfjs-dist/web/pdf_viewer.css';
pdfjs.GlobalWorkerOptions.workerSrc=worker;
type Props={url:string;page:number;onPage:(p:number)=>void;label:string;bbox?:number[]|null};
export default function PdfViewer({url,page,onPage,label,bbox}:Props){
 const [doc,setDoc]=useState<pdfjs.PDFDocumentProxy|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(true),[zoom,setZoom]=useState(1),[width,setWidth]=useState(700);
 const [query,setQuery]=useState(''),[matches,setMatches]=useState<{page:number;snippet:string}[]>([]),[searched,setSearched]=useState(false);
 const canvas=useRef<HTMLCanvasElement>(null),layer=useRef<HTMLDivElement>(null),host=useRef<HTMLDivElement>(null),viewportBox=useRef<HTMLDivElement>(null);
 const [box,setBox]=useState<number[]|null>(null);
 useEffect(()=>{viewportBox.current?.scrollTo({top:0,left:0})},[page,url]);
 useEffect(()=>{const el=viewportBox.current;if(!el)return;const o=new ResizeObserver(es=>setWidth(es[0].contentRect.width));o.observe(el);return()=>o.disconnect()},[]);
 useEffect(()=>{setBusy(true);setError('');setDoc(null);setMatches([]);setSearched(false);const task=pdfjs.getDocument({url,cMapUrl:'/pdf-assets/cmaps/',cMapPacked:true,standardFontDataUrl:'/pdf-assets/standard_fonts/',wasmUrl:'/pdf-assets/wasm/'});let alive=true;
 task.promise.then(d=>{if(alive)setDoc(d)}).catch(e=>{if(alive){setError('PDF 加载失败：'+e.message);setBusy(false)}});return()=>{alive=false;void task.destroy()};},[url]);
 useEffect(()=>{if(!doc||!canvas.current||!layer.current)return;let cancelled=false;let task:pdfjs.RenderTask|undefined;let textLayer:pdfjs.TextLayer|undefined;setBusy(true);
 (async()=>{const p=await doc.getPage(Math.max(1,Math.min(page,doc.numPages)));if(cancelled)return;const natural=p.getViewport({scale:1});const scale=Math.min((width-40)/natural.width,1.6)*zoom;const v=p.getViewport({scale:Math.max(.2,scale)});const c=canvas.current!;const dpr=window.devicePixelRatio||1;
 c.width=Math.floor(v.width*dpr);c.height=Math.floor(v.height*dpr);c.style.width=v.width+'px';c.style.height=v.height+'px';
 const ctx=c.getContext('2d')!;task=p.render({canvas:c,canvasContext:ctx,viewport:v,transform:dpr!==1?[dpr,0,0,dpr,0,0]:undefined});await task.promise;if(cancelled)return;
 const el=layer.current!;el.innerHTML='';el.style.setProperty('--scale-factor',String(v.scale));el.style.width=v.width+'px';el.style.height=v.height+'px';
 textLayer=new pdfjs.TextLayer({textContentSource:await p.getTextContent(),container:el,viewport:v});await textLayer.render();
 setBox(bbox?[bbox[0]*v.scale,bbox[1]*v.scale,(bbox[2]-bbox[0])*v.scale,(bbox[3]-bbox[1])*v.scale]:null);setBusy(false);
 })().catch(e=>{if(!cancelled&&e.name!=='RenderingCancelledException'){setError(e.message);setBusy(false)}});return()=>{cancelled=true;task?.cancel();textLayer?.cancel()};},[doc,page,zoom,width,bbox]);
 async function search(){if(!doc||!query.trim())return;setBusy(true);setSearched(true);const found=[];try{for(let n=1;n<=doc.numPages;n++){const p=await doc.getPage(n);const t=await p.getTextContent();const s=t.items.map(x=>'str'in x?x.str:'').join(' ');const i=s.toLowerCase().indexOf(query.toLowerCase());if(i>=0)found.push({page:n,snippet:s.slice(Math.max(0,i-25),i+100)})}setMatches(found);if(found.length)onPage(found[0].page)}finally{setBusy(false)}}
 return <div className="pdf-viewer" ref={host}>
 <div className="pdf-toolbar"><span className="pdf-label">{label}</span><Space size={3}>
 <Button aria-label={label+'上一页'} size="small" icon={<LeftOutlined/>} disabled={page<=1} onClick={()=>onPage(page-1)}/>
 <InputNumber aria-label={label+'页码'} size="small" controls={false} min={1} max={doc?.numPages||1} value={page} onChange={n=>n&&onPage(n)} style={{width:48}}/><span className="subtle">/ {doc?.numPages||'—'}</span>
 <Button aria-label={label+'下一页'} size="small" icon={<RightOutlined/>} disabled={!doc||page>=doc.numPages} onClick={()=>onPage(page+1)}/>
 </Space><Space size={2}><Tooltip title="缩小"><Button size="small" icon={<MinusOutlined/>} onClick={()=>setZoom(z=>Math.max(.4,z-.15))}/></Tooltip><span className="zoom">{Math.round(zoom*100)}%</span><Tooltip title="放大"><Button size="small" icon={<PlusOutlined/>} onClick={()=>setZoom(z=>Math.min(3,z+.15))}/></Tooltip><Tooltip title="全屏阅读"><Button size="small" icon={<FullscreenOutlined/>} onClick={()=>host.current?.requestFullscreen().catch(()=>{})}/></Tooltip></Space></div>
 <div className="pdf-search"><Input.Search size="small" placeholder="搜索此 PDF 全文" prefix={<SearchOutlined/>} value={query} onChange={e=>setQuery(e.target.value)} onSearch={search} allowClear/>{searched&&<span>{matches.length} 页匹配</span>}</div>
 {matches.length>0&&<div className="search-results">{matches.map(m=><button key={m.page} onClick={()=>onPage(m.page)}>第 {m.page} 页 · {m.snippet}</button>)}</div>}
 {error&&<Alert type="error" message={error} showIcon/>}<div className="pdf-scroll" ref={viewportBox}><Spin spinning={busy}><div className="pdf-sheet"><canvas ref={canvas}/><div className="textLayer" ref={layer}/>{box&&<div className="paragraph-highlight" style={{left:box[0],top:box[1],width:box[2],height:box[3]}}/>}</div></Spin></div>
 </div>
}

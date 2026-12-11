import {memo,useEffect,useRef,useState} from 'react';
import {Alert,Button,Modal} from 'antd';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';
import {figureUrl} from './markdownResources';

let sequence=0;
let library:Promise<typeof import('mermaid').default>|undefined;
function mermaidLibrary(){
 return library??=import('mermaid').then(({default:m})=>{
  m.initialize({startOnLoad:false,securityLevel:'strict',suppressErrorRendering:true,
   theme:'base',fontFamily:'Microsoft YaHei, Segoe UI, sans-serif',
   flowchart:{htmlLabels:false,useMaxWidth:true,curve:'linear'},
   themeVariables:{primaryColor:'#e3f1fb',primaryTextColor:'#215b85',primaryBorderColor:'#b8d3e6',lineColor:'#98a2aa',secondaryColor:'#f2f7fa',tertiaryColor:'#f4f8fb'}});
  return m;
 });
}

function MermaidDiagram({source}:{source:string}){
 const [url,setUrl]=useState(''),[error,setError]=useState(''),[expanded,setExpanded]=useState(false);
 const id=useRef('lm-diagram-'+(++sequence));
 useEffect(()=>{
  let live=true,objectUrl='';setUrl('');setError('');
  void mermaidLibrary().then(m=>m.render(id.current+'-'+(++sequence),source)).then(({svg})=>{
   if(!live)return;
   // SVG in an img is inert: no Markdown-generated scripts/foreign HTML in the DOM.
   objectUrl=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));setUrl(objectUrl);
  }).catch(e=>{if(live)setError(String(e instanceof Error?e.message:e).slice(0,350))});
  return()=>{live=false;if(objectUrl)URL.revokeObjectURL(objectUrl)};
 },[source]);
 if(error)return <div className="mermaid-error"><Alert type="warning" message="图形语法错误" description={error}/><details><summary>查看图形源码</summary><pre>{source}</pre></details></div>;
 return <figure className="mermaid-figure" aria-label="Mermaid 图形">
  {url?<><div className="diagram-scroll"><img src={url} alt="论文架构、流程或实验图"/></div><Button size="small" type="text" onClick={()=>setExpanded(true)}>放大图形</Button><Modal title="图形" open={expanded} onCancel={()=>setExpanded(false)} footer={null} width="92vw" destroyOnHidden><div className="diagram-expanded"><img src={url} alt="放大的论文图形"/></div></Modal></>:<span role="status">正在绘制图形…</span>}
 </figure>;
}

export default memo(function MarkdownPreview({pid,content}:{pid:string;content:string}){
 return <article className="markdown" aria-label="Markdown 预览"><ReactMarkdown
  remarkPlugins={[remarkGfm,remarkMath]}
  rehypePlugins={[[rehypeKatex,{trust:false,strict:'warn',throwOnError:false,maxExpand:1000,maxSize:20}]]}
  skipHtml
  urlTransform={(url,key)=>key==='src'?(figureUrl(pid,url)||''): /^(https?:|mailto:|#)/i.test(url)?url:''}
  components={{
   pre({children}){return <div className="markdown-code-block">{children}</div>},
   code({className,children,...props}){const source=String(children).replace(/\n$/,'');return /(?:^|\s)language-mermaid(?:\s|$)/.test(className||'')?<MermaidDiagram source={source}/>:<code className={className} {...props}>{children}</code>},
   img({src,alt}){return src?<img className="paper-figure" src={src} alt={alt||'文献配图'} loading="lazy" decoding="async"/>:<span className="image-blocked">图片路径无效，仅支持本篇 figures/ 资源</span>},
   a({href,children}){return <a href={href} target={href?.startsWith('#')?undefined:'_blank'} rel="noopener noreferrer">{children}</a>},
   table({children}){return <div className="markdown-table-scroll"><table>{children}</table></div>}
  }}
 >{content}</ReactMarkdown></article>;
});

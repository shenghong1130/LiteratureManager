export async function api<T=any>(path:string, options:RequestInit={}):Promise<T> {
  const res=await fetch('/api'+path,{...options,headers:options.body instanceof FormData ? options.headers : {'Content-Type':'application/json',...options.headers}});
  if(!res.ok) {const data=await res.json().catch(()=>({detail:res.statusText}));throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));}
  return res.json();
}
export const json=(method:string,body:unknown):RequestInit=>({method,body:JSON.stringify(body)});
export type Folder={id:string;name:string;parent_id:string|null};
export type Job={id:string;status:string;completed:number;total:number;error:string;pages:number[]|string;engine?:string;stage?:string};
export type Paper={id:string;title:string;authors:string;year:string;doi:string;keywords:string;favorite:boolean;page:number;pages:number;progress:number;folder_ids:string[];has_translation:boolean;editions:string[];translated_source:string;job:Job|null};
export const editionUrl=(id:string,edition:string,name:string,download=false)=>edition==='legacy'?fileUrl(id,name,download):`/api/papers/${id}/translations/${edition}/${name}${download?'?download=true':''}`;
export const fileUrl=(id:string,name:string,download=false)=>`/api/papers/${id}/files/${name}${download?'?download=true':''}`;
export const statusNames:Record<string,string>={queued:'等待中',running:'翻译中',paused:'已暂停',failed:'待重试',completed:'已完成',cancelled:'已取消'};

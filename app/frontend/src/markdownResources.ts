/** Markdown may read only this paper's figures; never fetch remote/tracking images. */
export function figureUrl(pid:string, source:string):string|undefined {
 if(!/^[a-f0-9]{32}$/.test(pid))return;
 let path:string;try{path=decodeURIComponent(source).replace(/^\.\//,'')}catch{return}
 if(!path.startsWith('figures/')||/[\\:#?\x00-\x1f]/.test(path))return;
 const parts=path.split('/');
 if(parts.some(p=>!p||p==='.'||p==='..')||! /\.(svg|png|jpe?g|webp|gif)$/i.test(path))return;
 return `/api/papers/${pid}/figures/${parts.slice(1).map(encodeURIComponent).join('/')}`;
}

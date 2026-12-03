import {useEffect,useRef,useState} from 'react';
import {api,json} from './api';

export type ReadingPosition={page?:number;offset?:number;at_top?:boolean;zoom?:number;fit?:'width'|'page'|'custom';tab?:string;edition?:string;collapsed?:boolean;comparison?:'pdf'|'paragraph'};
export {translatedPages,sourcePage,type PageMapping} from './readingGeometry';
// Flush the latest position when switching papers or closing the page.
export function useReadingStates(pid:string|null){
  const cache=useRef<Record<string,ReadingPosition>>({}),timers=useRef<Record<string,ReturnType<typeof setTimeout>>>({});
  const [loaded,setLoaded]=useState<string|null>(null);
  const failure=useRef(false);
  const cachePaper=useRef<string|null>(null);
  useEffect(()=>{
    let live=true;cache.current={};cachePaper.current=pid;setLoaded(null);failure.current=false;
    if(pid)api(`/papers/${pid}/reading-state`).then(s=>{if(live){cache.current=s;setLoaded(pid)}}).catch(()=>{if(live){failure.current=true;setLoaded(pid)}});
    const flush=()=>{if(!pid)return;for(const key of Object.keys(timers.current)){clearTimeout(timers.current[key]);delete timers.current[key];void fetch(`/api/papers/${pid}/reading-state/${key}`,{...json('PUT',cache.current[key]),keepalive:true});}};
    window.addEventListener('pagehide',flush);
    return()=>{live=false;flush();window.removeEventListener('pagehide',flush)};
  },[pid]);
  function save(key:string,state:ReadingPosition){
    if(!pid||loaded!==pid||cachePaper.current!==pid||failure.current)return;
    cache.current[key]={...cache.current[key],...state};clearTimeout(timers.current[key]);
    timers.current[key]=setTimeout(()=>{delete timers.current[key];void api(`/papers/${pid}/reading-state/${key}`,json('PUT',cache.current[key])).catch(()=>{})},650);
  }
  return {ready:!pid||loaded===pid,get:(key:string)=>cache.current[key]||{},save};
}

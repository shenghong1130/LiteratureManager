export type PageMapping={source_page:number;translated_start:number;translated_end?:number;source_appendix_page?:number};
export function translatedPages(mapping:PageMapping[],source:number):number[]{
  const m=mapping.find(m=>m.source_page===source);
  return m?Array.from({length:Math.max(1,(m.translated_end??m.translated_start)-m.translated_start+1)},(_,i)=>m.translated_start+i):[];
}
export function sourcePage(mapping:PageMapping[],translated:number){
  return mapping.find(m=>translated>=m.translated_start&&translated<=(m.source_appendix_page??m.translated_end??m.translated_start))?.source_page;
}
export function locatePage(rows:{page:number;top:number;height:number}[],readingTop:number){
  let row=rows[0];for(const candidate of rows){if(candidate.top<=readingTop)row=candidate;else break}
  return row?{page:row.page,offset:Math.max(0,Math.min(1,(readingTop-row.top)/row.height))}:{page:1,offset:0};
}

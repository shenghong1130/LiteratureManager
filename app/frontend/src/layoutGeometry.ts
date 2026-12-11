export function clampColumns(width:number,left:number,list:number):[number,number]{
 const available=Math.max(0,width-10),readerMin=Math.min(380,available*.45);
 const sideMin=Math.min(170,available*.22),listMin=Math.min(240,available*.28);
 const l=Math.max(sideMin,Math.min(left,380,available-readerMin-listMin));
 const m=Math.max(listMin,Math.min(list,620,available-readerMin-l));
 return [Math.floor(l),Math.floor(m)];
}

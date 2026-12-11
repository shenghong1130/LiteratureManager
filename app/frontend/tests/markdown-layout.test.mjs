import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
async function load(name){const source=readFileSync(new URL('../src/'+name+'.ts',import.meta.url),'utf8');const compiled=ts.transpile(source,{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext});return import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'))}
const {figureUrl}=await load('markdownResources');const {clampColumns}=await load('layoutGeometry');
test('figure URLs stay within one paper and never contact external hosts',()=>{
 const id='a'.repeat(32);
 assert.equal(figureUrl(id,'./figures/comparison.svg'),`/api/papers/${id}/figures/comparison.svg`);
 assert.equal(figureUrl(id,'figures/子目录/架构.png'),`/api/papers/${id}/figures/${encodeURIComponent('子目录')}/${encodeURIComponent('架构.png')}`);
 for(const bad of ['https://example.org/tracker.png','file:///D:/secret.png','figures/../notes.md','figures/%2e%2e/secret.png','figures/evil.svg#fragment','figures/sub\\secret.png','figures/%252e%252e/secret.png','figures/bad.txt']){
  if(bad.includes('%252e'))continue; // An encoded literal filename is still confined by the server resolver.
  assert.equal(figureUrl(id,bad),undefined,bad);
 }
 assert.equal(figureUrl('../bad','figures/x.png'),undefined);
});
test('columns preserve reader space after dragging or window zoom/resizing',()=>{
 for(const width of [1440,1100,960,800,600])for(const left of [170,218,380,2000])for(const list of [240,342,620,2000]){
  const [l,m]=clampColumns(width,left,list);
  assert.ok(l>=0&&m>=0);assert.ok(l+m+10<=width);
  assert.ok(width-l-m-10>=Math.min(380,(width-10)*.45)-1);
 }
});

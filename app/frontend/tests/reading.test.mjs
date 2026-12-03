import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
const source=readFileSync(new URL('../src/readingGeometry.ts',import.meta.url),'utf8');
const compiled=ts.transpile(source,{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext});
const {translatedPages,sourcePage,locatePage}=await import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'));

test('one source page maps to all translated pages, excluding the source appendix',()=>{
  const mapping=[{source_page:1,translated_start:1,translated_end:3,source_appendix_page:4},{source_page:3,translated_start:5,translated_end:6,source_appendix_page:7}];
  assert.deepEqual(translatedPages(mapping,1),[1,2,3]);
  assert.deepEqual(translatedPages(mapping,2),[]);
  assert.deepEqual(translatedPages(mapping,3),[5,6]);
  assert.equal(sourcePage(mapping,4),1);
  assert.equal(sourcePage(mapping,6),3);
  assert.equal(sourcePage(mapping,8),undefined);
});
test('PDF2ZH page scope never invents mappings for untranslated pages',()=>{
  const mapping=[{source_page:3,translated_start:3}];
  assert.deepEqual(translatedPages(mapping,1),[]);
  assert.deepEqual(translatedPages(mapping,3),[3]);
});
test('scroll identifies current page and fractional position independently of page height',()=>{
  const rows=[{page:1,top:-750,height:900},{page:2,top:180,height:2200},{page:3,top:2410,height:600}];
  assert.deepEqual(locatePage(rows,400),{page:2,offset:.1});
  assert.deepEqual(locatePage(rows,-1000),{page:1,offset:0});
  assert.deepEqual(locatePage(rows,3500),{page:3,offset:1});
});

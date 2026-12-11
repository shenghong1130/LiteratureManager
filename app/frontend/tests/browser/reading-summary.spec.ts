import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import path from 'node:path';

const root=path.resolve(process.cwd(),'../..');
const pact='7f6b26dc8a004a5097168a7b924ae77f';
// Exercise the real UI without changing the user's saved reading position.
test.beforeEach(async({page})=>{
 await page.route(/\/api\/papers\/[^/]+\/(?:reading-state(?:\/[^/?]+)?|progress)(?:\?.*)?$/,async route=>{
  if(route.request().method()==='PUT')await route.fulfill({json:{ok:true}});
  else await route.continue();
 });
});
async function openPaper(page:any,pid:string){
 const r=await page.request.get('/api/papers/'+pid);const p=await r.json();
 await page.locator('.paper-card').filter({has:page.getByRole('heading',{name:p.title,exact:true})}).click();
 await expect(page.locator('.reader-heading h2')).toHaveText(p.title);
 await expect(page.getByRole('tab',{name:'文献总结',exact:true})).toBeVisible();
 await page.getByRole('tab',{name:'文献总结',exact:true}).click();
 await expect(page.locator('.markdown h1')).toBeVisible();
}

test('all actual papers render their own summaries, diagrams, tables and math',async({page})=>{
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('/');await expect(page.locator('.paper-card').first()).toBeVisible();
 const papers=await (await page.request.get('/api/papers')).json();
 for(const paper of papers){
  const content=(await (await page.request.get(`/api/papers/${paper.id}/documents/summary`)).json()).content;
  if(!content.includes('## 12.'))continue; // Self-authored fixtures need no research summary.
  await openPaper(page,paper.id);
  await expect(page.locator('.markdown h1')).toHaveText(content.split('\n')[0].slice(2));
  await expect(page.locator('.markdown h2')).toHaveCount(12);
  const count=(content.match(/```mermaid/g)||[]).length;
  await expect(page.locator('.mermaid-figure')).toHaveCount(count);
  await expect(page.locator('.mermaid-figure .diagram-scroll img')).toHaveCount(count,{timeout:45000});
  await expect(page.locator('.mermaid-error')).toHaveCount(0);
  if(content.includes('$'))await expect(page.locator('.markdown .katex').first()).toBeAttached();
  await expect(page.locator('.markdown-table-scroll').first()).toBeVisible();
  for(const img of await page.locator('.mermaid-figure .diagram-scroll img').all())
   await expect.poll(()=>img.evaluate((el:HTMLImageElement)=>el.complete&&el.naturalWidth>0)).toBeTruthy();
 }
 expect(errors).toEqual([]);
 await openPaper(page,pact);
 const diagramUrl=await page.locator('.diagram-scroll img').first().getAttribute('src');
 // Background task polling must not unmount/rebuild unchanged diagrams.
 await page.waitForTimeout(4800);
 await expect(page.locator('.diagram-scroll img').first()).toHaveAttribute('src',diagramUrl!);
 expect((await page.locator('.diagram-scroll img').first().boundingBox())!.height).toBeLessThanOrEqual(761);
 await page.getByRole('button',{name:'放大图形',exact:true}).first().click();
 await expect(page.locator('.diagram-expanded img')).toBeVisible();
 await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.locator('img.paper-figure').scrollIntoViewIfNeeded();
 await expect.poll(()=>page.locator('img.paper-figure').evaluate((el:HTMLImageElement)=>el.complete&&el.naturalWidth>0)).toBeTruthy();
 await page.locator('.reader').evaluate((el:HTMLElement)=>{el.scrollTop=0});
 await page.screenshot({path:path.join(root,'tmp/summary-PACT-full.png'),fullPage:false});
});

test('columns, resizers, compact header, continuous PDF and bilingual reading',async({page})=>{
 await page.goto('/');await expect(page.locator('.paper-card').first()).toBeVisible();
 await expect(page.locator('.brand .ant-tag')).toHaveCount(0);
 await openPaper(page,pact);
 for(const width of [1440,1100,960,800]){
  await page.setViewportSize({width,height:960});
  await expect.poll(async()=>page.locator('.workspace').evaluate(el=>{
   const children=Array.from(el.children) as HTMLElement[];
   return children.every((x,i)=>!i||x.getBoundingClientRect().left>=children[i-1].getBoundingClientRect().right-.5);
  })).toBeTruthy();
  const handles=page.getByRole('separator');
  for(let i=0;i<2;i++){
   const b=await handles.nth(i).boundingBox();if(!b)throw Error('Missing resizer');
   await page.mouse.move(b.x+2,b.y+50);await page.mouse.down();await page.mouse.move(width-25,b.y+50,{steps:8});await page.mouse.up();
  }
  const geometry=await page.evaluate(()=>{
   const read=(selector:string)=>{const el=document.querySelector(selector) as HTMLElement;const rect=el.getBoundingClientRect();return {left:rect.left,right:rect.right,width:rect.width,scrollWidth:el.scrollWidth,clientWidth:el.clientWidth,overflow:getComputedStyle(el).overflowX}};
   return {sidebar:read('.library-sidebar'),list:read('.paper-panel'),spin:read('.ant-spin-container'),reader:read('.reader'),body:document.documentElement.scrollWidth,viewport:innerWidth,cards:[...document.querySelectorAll('.paper-card')].map(el=>({left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right}))};
  });
  expect(geometry.body).toBeLessThanOrEqual(geometry.viewport+1);
  expect(geometry.reader.width).toBeGreaterThanOrEqual(width>=960?379:340);
  expect(geometry.cards.every(c=>c.left>=geometry.list.left&&c.right<=geometry.list.right)).toBeTruthy();
 }
 await page.setViewportSize({width:1440,height:1000});
 await page.getByRole('tab',{name:'英文原文',exact:true}).click();
 await expect(page.locator('.pdf-spread')).toHaveCount(9);
 await expect(page.locator('.pdf-sheet canvas').first()).toBeVisible();
 await page.locator('.reader').evaluate((el:HTMLElement)=>{el.scrollTop=1000});
 await expect.poll(()=>page.locator('.reader-heading').evaluate(el=>el.getBoundingClientRect().bottom)).toBeLessThan(58);
 await page.getByRole('tab',{name:'双语对照',exact:true}).click();
 await expect(page.locator('.pdf-page-column').nth(1)).toBeVisible();
 await expect(page.locator('.pdf-sheet canvas').nth(1)).toBeVisible();
 await page.getByRole('button',{name:'沉浸阅读',exact:true}).click();
 await expect(page.locator('.library-sidebar')).toHaveCount(0);
 await page.getByRole('button',{name:'返回三栏',exact:true}).click();
 await expect(page.locator('.library-sidebar')).toBeVisible();
});

test('safe Markdown, isolated Mermaid errors, live edits and autosave',async({page})=>{
 const original=await readFile(path.join(root,`data/library/${pact}/summary.md`),'utf8');
 let saved='';let posts=0;
 await page.route(`**/api/papers/${pact}/documents/summary`,async route=>{
  if(route.request().method()==='PUT'){saved=route.request().postDataJSON().content;posts++;await route.fulfill({json:{ok:true}})}
  else await route.fulfill({json:{content:original}});
 });
 await page.goto('/');await expect(page.locator('.paper-card').first()).toBeVisible();await openPaper(page,pact);
 await page.getByRole('button',{name:'Markdown 编辑',exact:true}).click();
 const probe='# Markdown 验收\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n行内 $F_{\\max}$。\n\n$$\n\\begin{bmatrix}1&2\\\\3&4\\end{bmatrix}+\\sum_{i=1}^{n}\\alpha_i\n$$\n\n```mermaid\nflowchart TD\n A[输入] --> B{通过?}\n B -->|是| C[输出]\n B -->|否| A\n```\n\n```mermaid\nflowchart TD\n this is broken !!!\n```\n\n![本地图片](./figures/comparison.svg)\n\n![外部图片](https://example.invalid/tracker.png)\n\n<script>window.LM_UNSAFE=true</script>\n\n[危险链接](javascript:alert(1))';
 await page.locator('.editor textarea').fill(probe);
 await expect.poll(()=>posts).toBeGreaterThan(0);expect(saved).toBe(probe);
 await page.getByRole('button',{name:/预\s*览/,}).click();
 await expect(page.locator('.diagram-scroll img')).toHaveCount(1);
 await expect(page.locator('.mermaid-error')).toHaveCount(1);
 await expect(page.locator('.katex-display')).toHaveCount(1);
 await expect(page.locator('.image-blocked')).toHaveCount(1);
 await expect(page.locator('.markdown script')).toHaveCount(0);
 expect(await page.evaluate(()=>Boolean((window as any).LM_UNSAFE))).toBe(false);
 expect(await page.locator('.markdown a').last().getAttribute('href')).toBe('');
 await page.getByRole('button',{name:'Markdown 编辑',exact:true}).click();
 await page.locator('.editor textarea').fill('# 编辑后图形\n\n```mermaid\nflowchart LR\n X[新输入] --> Y[新输出]\n```');
 await page.getByRole('button',{name:/预\s*览/,}).click();
 await expect(page.locator('.mermaid-error')).toHaveCount(0);
 await expect(page.locator('.diagram-scroll img')).toHaveCount(1);
 await expect(page.locator('.markdown h1')).toHaveText('编辑后图形');
});

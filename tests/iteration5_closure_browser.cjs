const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const { spawn } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const assert = require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const folder=fs.mkdtempSync(path.join(os.tmpdir(),'travel-ui-'));
const backend=spawn(path.join(root,'backend/.venv/Scripts/python.exe'),['-c',"import os;from pathlib import Path;import main,uvicorn;main.DB=Path(os.environ['TRAVEL_TEST_DB']);uvicorn.run(main.app,host='127.0.0.1',port=18000,log_level='error')"],{cwd:path.join(root,'backend'),env:{...process.env,TRAVEL_TEST_DB:path.join(folder,'test.db')},windowsHide:true,stdio:'ignore'});
const vite=spawn(process.execPath,[path.join(root,'frontend/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','18174','--strictPort','--bypass-lock'],{cwd:path.join(root,'frontend'),windowsHide:true,stdio:'ignore'});
let browser;
async function ready(url){for(let i=0;i<100;i++){try{if((await fetch(url)).ok)return}catch{} await new Promise(r=>setTimeout(r,100))}throw new Error('Server not ready')}
(async()=>{
 try{
  await Promise.all([ready('http://127.0.0.1:18000/api/v1/trips'),ready('http://127.0.0.1:18174')]);
  browser=await chromium.launch({channel:'msedge',headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:1050}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  // Send the Vite proxy requests to the isolated backend instead of the developer database.
  await page.route('**/api/v1/**',async route=>{
   const req=route.request(), url=new URL(req.url());
   const response=await route.fetch({url:'http://127.0.0.1:18000'+url.pathname+url.search});
   await route.fulfill({response});
  });
  await page.goto('http://127.0.0.1:18174');
  await page.getByRole('button',{name:'创建三日旅行',exact:false}).click();await page.locator('.day-tabs').waitFor();
  await page.locator('.spot-card').filter({has:page.getByRole('heading',{name:'湖畔公园',exact:true})}).getByRole('button',{name:'加入当天',exact:false}).click();
  await page.getByRole('button',{name:'标记到访湖畔公园',exact:true}).click();await page.getByLabel('评分湖畔公园',{exact:true}).selectOption('5');await page.getByLabel('心得湖畔公园',{exact:true}).fill('<script>window.bad=1</script>风景很好');
  await page.getByRole('button',{name:'保存旅行',exact:true}).click();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();
  await page.reload();await page.getByRole('button',{name:'我的三日旅行',exact:false}).click();assert.equal(await page.getByLabel('评分湖畔公园',{exact:true}).inputValue(),'5');assert.ok((await page.getByLabel('心得湖畔公园',{exact:true}).inputValue()).includes('<script>'));assert.ok(await page.evaluate(()=>!window.bad));
  page.once('dialog',d=>d.dismiss());await page.getByRole('button',{name:'取消打卡湖畔公园',exact:true}).click();assert.equal(await page.getByLabel('评分湖畔公园',{exact:true}).inputValue(),'5');
  await page.getByLabel('移动日期湖畔公园',{exact:true}).selectOption('1');await page.locator('.day-tabs button').nth(1).click();assert.equal(await page.getByLabel('评分湖畔公园',{exact:true}).inputValue(),'5');
  await page.locator('.day-tabs button').nth(0).click();await page.locator('.spot-card').filter({has:page.getByRole('heading',{name:'湖畔公园',exact:true})}).getByRole('button',{name:'加入当天',exact:false}).click();assert.equal(await page.getByRole('button',{name:'标记到访湖畔公园',exact:true}).count(),1);
  await page.locator('.day-tabs button').nth(1).click();assert.equal(await page.getByLabel('评分湖畔公园',{exact:true}).inputValue(),'5');
  page.once('dialog',d=>d.accept());await page.getByRole('button',{name:'取消打卡湖畔公园',exact:true}).click();assert.equal(await page.locator('.check-in textarea').count(),0);
  await page.getByRole('button',{name:'标记到访湖畔公园',exact:true}).click();await page.getByLabel('心得湖畔公园',{exact:true}).fill('x'.repeat(500));await page.locator('.item-toolbar').getByRole('button',{name:'删除',exact:true}).click();
  await page.getByRole('button',{name:'保存旅行',exact:true}).click();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();await page.reload();await page.getByRole('button',{name:'我的三日旅行',exact:false}).click();await page.locator('.day-tabs button').nth(1).click();assert.equal(await page.locator('.itinerary-card').count(),0);
  await page.locator('.day-tabs button').nth(0).click();assert.equal(await page.getByRole('button',{name:'标记到访湖畔公园',exact:true}).count(),1);
  await page.setViewportSize({width:390,height:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));assert.deepEqual(errors,[]);
  console.log('PASS closure independent same-place items, delete/save/reload, 500-char input; checkin persistence, plain text, cancel preserve, cross-day retain, confirm clear and mobile');
 }finally{
  if(browser)await browser.close();
  backend.kill();vite.kill();
 }
})().catch(e=>{console.error(e);process.exitCode=1});

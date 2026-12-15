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
  let failRecommendation=false;
  await page.route('**/api/v1/**',async route=>{
   const req=route.request(), url=new URL(req.url());
   if(failRecommendation&&url.pathname.endsWith('/recommendations')){await route.fulfill({status:500,json:{message:'推荐暂不可用'}});return}
   const response=await route.fetch({url:'http://127.0.0.1:18000'+url.pathname+url.search});
   await route.fulfill({response});
  });
  await page.goto('http://127.0.0.1:18174');
  await page.getByRole('button',{name:'创建三日旅行',exact:false}).click();await page.locator('.day-tabs').waitFor();
  await page.getByLabel('偏好标签',{exact:true}).fill('面食');await page.getByRole('button',{name:'查询推荐',exact:true}).click();await page.locator('.recommendation').first().waitFor();
  assert.ok((await page.locator('.recommendation').first().innerText()).includes('津味面馆'));assert.equal(await page.locator('.itinerary-card').count(),0);
  await page.locator('.recommendation').first().getByRole('button',{name:'加入当天',exact:true}).click();assert.equal(await page.locator('.itinerary-card').count(),1);
  await page.getByLabel('参考费用上限（元）',{exact:true}).fill('0');await page.getByRole('button',{name:'查询推荐',exact:true}).click();await page.getByText('没有满足条件的地点',{exact:true}).waitFor();assert.equal(await page.locator('.itinerary-card').count(),1);
  failRecommendation=true;await page.getByRole('button',{name:'查询推荐',exact:true}).focus();await page.keyboard.press('Enter');await page.getByRole('alert').filter({hasText:'推荐暂不可用'}).waitFor();assert.equal(await page.locator('.itinerary-card').count(),1);
  failRecommendation=false;await page.getByLabel('参考费用上限（元）',{exact:true}).fill('100');await page.getByRole('button',{name:'查询推荐',exact:true}).focus();await page.keyboard.press('Enter');await page.locator('.recommendation').first().waitFor();
  await page.setViewportSize({width:390,height:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));assert.deepEqual(errors,[]);
  console.log('PASS S5-B01 recommendation reason, no auto mutation, explicit add, empty state, 390px');
 }finally{
  if(browser)await browser.close();
  backend.kill();vite.kill();
 }
})().catch(e=>{console.error(e);process.exitCode=1});

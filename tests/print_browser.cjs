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
  for(const name of ['城市博物馆','津味面馆'])await page.locator('.spot-card').filter({has:page.getByRole('heading',{name,exact:true})}).getByRole('button',{name:'加入当天',exact:false}).click();
  await page.getByRole('button',{name:'标记到访城市博物馆',exact:true}).click();await page.getByLabel('评分城市博物馆',{exact:true}).selectOption('4');
  page.setDefaultTimeout(5000);
  await page.locator('.issues button').filter({hasText:'缺少交通'}).click();
  assert.ok(await page.locator('.itinerary-card').last().evaluate(el=>el===document.activeElement&&el.classList.contains('highlight')));
  for(const [i,value] of [[1,'23:50'],[0,'23:40']]){
   const field=page.locator('.time-controls input[type=time]').nth(i);
   await field.fill(value);await field.blur();
  }
  await page.locator('.issues button').filter({hasText:'城市博物馆 超出营业'}).click();
  assert.ok(await page.locator('.itinerary-card').first().evaluate(el=>el===document.activeElement));
  await page.locator('.issues button').filter({hasText:'超出每日结束'}).click();
  await page.locator('.itinerary-card textarea').first().fill('私人心得测试');
  const time=page.locator('.recommend-panel input[type=time]'),query=page.locator('.recommend-panel button').first();
  await time.fill('');await query.click();await page.getByText('请选择开始时刻').waitFor();
  for(const [value,expected] of [['00:00',0],['23:59',1439]]){
   await time.fill(value);
   const request=page.waitForRequest(r=>r.url().includes('/recommendations?'));
   await query.click();assert.equal(new URL((await request).url()).searchParams.get('startMinutes'),String(expected));
  }
  await page.evaluate(()=>window.print=()=>window.printCalled=true);
  await page.getByText('打印行程',{exact:true}).click();assert.ok(await page.evaluate(()=>window.printCalled));
  await page.emulateMedia({media:'print'});
  assert.equal(await page.locator('.trip-paper h2').count(),3);
  assert.match(await page.locator('.trip-paper').innerText(),/未保存草案.*48.00/);
  assert.doesNotMatch(await page.locator(".trip-paper").innerText(),/私人心得测试|评分/);
  assert.ok(await page.locator('main').isHidden());
  assert.ok((await page.pdf()).length>1000);
  await page.emulateMedia({media:'screen'});
  assert.equal(await page.getByLabel('评分城市博物馆',{exact:true}).inputValue(),'4');
  assert.deepEqual(errors,[]);console.log('PASS conflict focus, time, print');
 }finally{
  if(browser)await browser.close();
  backend.kill();vite.kill();
 }
})().catch(e=>{console.error(e);process.exitCode=1});

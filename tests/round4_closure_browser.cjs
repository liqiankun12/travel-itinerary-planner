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
  const pairs=[['湖畔公园','城市博物馆','11:50','22.00'],['湖畔公园','古街','11:15','0.00'],['湖畔公园','植物园','12:05','34.00'],['城市博物馆','古街','11:40','20.00'],['城市博物馆','植物园','12:25','52.00'],['古街','植物园','12:00','32.00']];
  for(const [first,second,end,cost] of pairs){
   await page.getByRole('button',{name:'创建三日旅行',exact:false}).click();await page.locator('.day-tabs').waitFor();
   for(const name of [first,second])await page.locator('.spot-card').filter({has:page.getByRole('heading',{name,exact:true})}).getByRole('button',{name:'加入当天',exact:false}).click();
   assert.ok((await page.locator('.schedule-line').nth(1).innerText()).includes(end));assert.ok((await page.locator('.expense-panel').innerText()).includes('当日已知费用 ¥'+cost));
   await page.getByRole('button',{name:'保存旅行',exact:true}).click();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();
   await page.locator('.back-link').click();
  }
  await page.getByRole('button',{name:'创建三日旅行',exact:false}).click();await page.locator('.day-tabs').waitFor();
  const date=page.getByLabel('修改出发日期',{exact:true});const initial=await date.inputValue();
  page.once('dialog',d=>d.dismiss());await date.fill('2027-01-01');await date.press('Tab');assert.equal(await date.inputValue(),initial);
  page.once('dialog',d=>d.accept());await date.fill('2027-01-01');await date.press('Tab');assert.equal(await date.inputValue(),'2027-01-01');
  await page.getByRole('button',{name:'保存旅行',exact:true}).click();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();
  assert.deepEqual(errors,[]);console.log('PASS six independent transport hand calculations, date cancel/confirm/save, no page errors');
 }finally{
  if(browser)await browser.close();
  backend.kill();vite.kill();
 }
})().catch(e=>{console.error(e);process.exitCode=1});

import { chromium } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';
const cfg=JSON.parse(process.argv[2]); const {a,b,a2}=cfg;
const browser=await chromium.launch({headless:true,args:['--host-resolver-rules=MAP evil.test 127.0.0.1']});
const context=await browser.newContext(); const page=await context.newPage(); const errs=[];
await page.goto(a.url,{waitUntil:'domcontentloaded'}); await page.waitForTimeout(1200);
const aCookies=await context.cookies(a.origin); const aSession=await context.request.get(a.origin+'/api/local/session');
await page.goto(b.url,{waitUntil:'domcontentloaded'}); await page.waitForTimeout(1200);
const bCookies=await context.cookies(b.origin); const bSession=await context.request.get(b.origin+'/api/local/session');
const crossPort=await context.request.get(`http://c4a.localhost:${a2.port}/api/local/session`);
let evilStatus=null; try { const r=await page.goto(`http://evil.test:${cfg.evil_port}/healthz`,{waitUntil:'domcontentloaded'}); evilStatus=r? r.status():null; } catch(e) { evilStatus='ERROR:'+e.message.slice(0,80); }
console.log(JSON.stringify({aCookies:aCookies.map(c=>c.name),bCookies:bCookies.map(c=>c.name),aSession:aSession.status(),bSession:bSession.status(),crossPortSameHostOtherPort:crossPort.status(),evilHostStatus:evilStatus,pageErrors:errs},null,2));
await browser.close();

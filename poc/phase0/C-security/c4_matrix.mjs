import { chromium, firefox, webkit } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';
const [u1,u2,u3,origin]=process.argv.slice(2); const engines={chromium,firefox,webkit}; const urls={chromium:u1,firefox:u2,webkit:u3}; const out=[];
for (const [name,engine] of Object.entries(engines)) {
  const browser=await engine.launch({headless:true}); const context=await browser.newContext();
  const page=await context.newPage(); const errs=[]; page.on('pageerror',e=>errs.push('PAGE:'+e.message)); page.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
  await page.goto(urls[name],{waitUntil:'domcontentloaded'}); await page.waitForTimeout(1500);
  const pageUrl=page.url(); const hash=await page.evaluate(()=>location.hash); const cookies=await context.cookies(origin); const session=await context.request.get(origin+'/api/local/session');
  out.push({engine:name,pageUrl,hash,cookies:cookies.map(c=>({name:c.name,httpOnly:c.httpOnly,sameSite:c.sameSite,secure:c.secure,path:c.path})),sessionStatus:session.status(),errors:errs.slice(0,5)}); await browser.close();
}
console.log(JSON.stringify(out,null,2));

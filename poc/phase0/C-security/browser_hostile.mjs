// LOCAL-P0-C browser hostile matrix: real Chrome, Playwright engines,
// iframe/img/script/CORP/fetch, DNS rebinding dual-layer evidence.
import { chromium, firefox, webkit } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';

const cfg = JSON.parse(process.argv[2] || '{}');
const results = {};

// ── helper: create an attacker page that embeds the target ──
function attackerHtml(target, vector) {
  const vectors = {
    iframe: `<iframe src="${target}" style="width:400px;height:300px" id="v"></iframe>`,
    img: `<img src="${target}" onerror="document.title='IMG_ERR'" onload="document.title='IMG_OK'" id="v">`,
    script: `<script src="${target}" onerror="document.title='SCRIPT_ERR'" onload="document.title='SCRIPT_OK'" id="v"></scr`+`ipt>`,
    fetch: `<script>fetch("${target}",{mode:"no-cors"}).then(r=>document.title="FETCH_"+r.status).catch(e=>document.title="FETCH_ERR:"+e.message.slice(0,30))</scr`+`ipt>`,
    fetch_cors: `<script>fetch("${target}",{mode:"cors",credentials:"include"}).then(r=>document.title="FETCHCORS_"+r.status).catch(e=>document.title="FETCHCORS_ERR")</scr`+`ipt>`,
  };
  return `<!doctype html><html><head><title>attacker</title></head><body><h1>evil</h1>${vectors[vector]||''}</body></html>`;
}

// ── test one engine ──
async function testEngine(name, engine, opts = {}) {
  const out = { engine: name, bootstrap: null, embed: {}, dnsRebind: null, errors: [] };
  try {
    const browser = await engine.launch({ headless: true, ...opts });
    const context = await browser.newContext();
    const page = await context.newPage();
    page.on('pageerror', e => out.errors.push('PAGE:' + e.message.slice(0, 60)));

    // 1) bootstrap flow (valid host)
    if (cfg.url) {
      await page.goto(cfg.url, { waitUntil: 'domcontentloaded', timeout: 10000 });
      await page.waitForTimeout(1500);
      const cookies = await context.cookies(cfg.origin);
      const session = await context.request.get(cfg.origin + '/api/local/session').catch(() => null);
      out.bootstrap = {
        url: page.url().slice(0, 60),
        hashStripped: !page.url().includes('#n='),
        cookieCount: cookies.length,
        cookieFlags: cookies.map(c => ({ n: c.name, httpOnly: c.httpOnly, sameSite: c.sameSite })),
        sessionStatus: session ? session.status() : 'REQ_ERR',
      };
    }

    // 2) embed vectors (attacker page loads target resources)
    if (cfg.origin && cfg.healthPath) {
      for (const vector of ['iframe', 'img', 'script', 'fetch', 'fetch_cors']) {
        try {
          const attackPage = await context.newPage();
          // Serve the attacker page via data: URL (cross-origin from target)
          const html = attackerHtml(cfg.origin + cfg.healthPath, vector);
          await attackPage.goto('data:text/html;base64,' + Buffer.from(html).toString('base64'), { timeout: 5000 });
          await attackPage.waitForTimeout(2000);
          const title = await attackPage.title();
          out.embed[vector] = { title: title.slice(0, 50) };
          if (vector === 'iframe') {
            const frame = attackPage.frames().find(f => f !== attackPage.mainFrame());
            out.embed[vector].frameCount = attackPage.frames().length - 1;
            out.embed[vector].frameUrl = frame ? frame.url().slice(0, 50) : 'none';
          }
          await attackPage.close();
        } catch (e) {
          out.embed[vector] = { error: e.message.slice(0, 60) };
        }
      }
    }

    // 3) DNS rebinding (evil.test mapped to 127.0.0.1)
    if (cfg.dnsPort) {
      try {
        const r = await page.goto(`http://evil.test:${cfg.dnsPort}/healthz`, { timeout: 6000 });
        out.dnsRebind = { status: r ? r.status() : 'null', outcome: 'RESPONSE_RECEIVED' };
      } catch (e) {
        const msg = e.message || '';
        out.dnsRebind = {
          status: 'BLOCKED',
          outcome: msg.includes('ERR_EMPTY_RESPONSE') ? 'CHROMIUM_DNS_REBINDING_BLOCK'
                   : msg.includes('ERR_CONNECTION_REFUSED') ? 'CONN_REFUSED'
                   : msg.slice(0, 80),
        };
      }
    }

    await browser.close();
  } catch (e) {
    out.errors.push('FATAL:' + e.message.slice(0, 80));
  }
  return out;
}

// ── run matrix ──
const engines = [
  ['chromium', chromium, {}],
  ['chromium+evil', chromium, { args: ['--host-resolver-rules=MAP evil.test 127.0.0.1'] }],
  ['firefox', firefox, {}],
  ['firefox+evil', firefox, { args: [] }], // firefox uses prefs, not args
  ['webkit', webkit, {}],
];

// Real Chrome via Playwright channel
if (chromium) {
  engines.push(['chrome-real', chromium, { channel: 'chrome' }]);
  engines.push(['chrome-real+evil', chromium, { channel: 'chrome', args: ['--host-resolver-rules=MAP evil.test 127.0.0.1'] }]);
}

for (const [name, engine, opts] of engines) {
  results[name] = await testEngine(name, engine, opts);
}

console.log(JSON.stringify(results, null, 2));

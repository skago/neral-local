#!/usr/bin/env node
// LOCAL-P0-A A-13 locale click-through + A-14 invalid-id (POC-only).
import { chromium } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';

const port = process.argv[2];
const origin = `http://127.0.0.1:${port}`;
let collecting = true;
const LABELS = {
  'en': { start: 'Start on this one', decision: 'Record my decision', confirm: /confirm.*record as my decision/i, now: 'Record what\'s happening now', done: 'Done as decided', final: 'It has run its course', record: 'Record the outcome', learn: 'See what this experience can teach us' },
  'zh-CN': { start: '开始想这件事', decision: '记录我的决定', confirm: '确认记录为我的决定', now: '记录现在发生的情况', done: '按原决定完成', final: '已经告一段落', record: '记录结果', learn: '看看这次能学到什么' },
  'zh-TW': { start: '開始想這件事', decision: '記錄我的決定', confirm: '確認記錄為我的決定', now: '記錄現在發生的情況', done: '按原決定完成', final: '已經告一段落', record: '記錄結果', learn: '看看這次能學到什麼' },
};

async function journey(page, L) {
  const errs = [];
  collecting = true;
  page.on('pageerror', (e) => { if (collecting) errs.push('PAGE:' + e.message); });
  page.on('console', (m) => { if (collecting && m.type() === 'error') errs.push(m.text()); });
  await page.goto(`${origin}/`, { waitUntil: 'networkidle' });
  await page.locator('textarea').first().fill('Locale journey seed');
  await page.getByRole('button', { name: L.start }).click();
  await page.waitForTimeout(1000);
  await page.getByRole('button', { name: L.decision }).click();
  await page.waitForTimeout(250);
  const t = page.locator('textarea');
  await t.nth(0).fill('Choose the smaller team');
  await t.nth(1).fill('More ownership matters');
  await page.getByRole('button', { name: L.confirm }).click();
  await page.waitForTimeout(900);
  await page.getByRole('button', { name: L.now }).click();
  await page.waitForTimeout(250);
  await page.getByRole('button', { name: L.done }).click();
  await page.getByRole('button', { name: L.final }).click();
  const ot = page.locator('textarea');
  await ot.nth(0).fill('Shipped the smaller project');
  await ot.nth(1).fill('Ownership mattered more');
  await page.getByRole('button', { name: L.record }).click();
  await page.waitForTimeout(900);
  await page.getByRole('button', { name: L.learn }).click();
  await page.waitForTimeout(900);
  const body = await page.locator('body').innerText();
  const diag = await page.evaluate(() => window.__NERAL_A_I18N__ ? window.__NERAL_A_I18N__.diagnostics() : null);
  return { body, diag, errs };
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  const results = [];
  for (const [locale, L] of Object.entries(LABELS)) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.addInitScript((l) => { try { localStorage.setItem('neral.a.locale', l); } catch {} }, locale);
    const r = await journey(page, L);
    const lang = await page.evaluate(() => document.documentElement.lang);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(500);
    const afterReload = await page.locator('body').innerText();
    collecting = false;
    await page.goto(`${origin}/workspace/does-not-exist`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(300);
    const invalidBody = await page.locator('body').innerText();
    results.push({
      locale,
      lang,
      hasDecision: r.body.includes('Choose the smaller team') || /Choose the smaller team|Choose the smaller team/.test(r.body),
      review: /review/i.test(r.body) || /学习|回顾|Review/i.test(r.body) || /review|學到|回顾/i.test(r.body),
      reloadPreserved: afterReload.length > 0,
      invalidNotFound: /not found|找不到|沒有找到|没有找到|Couldn't find|Page not found|無法找到/i.test(invalidBody),
      missingKeys: r.diag?.keys ?? [],
      missingParams: r.diag?.params ?? [],
      errors: r.errs,
    });
    await page.close();
  }
  await browser.close();
  const fail = results.filter((x) => !x.hasDecision || !x.review || !x.reloadPreserved || !x.invalidNotFound || x.missingKeys.length || x.missingParams.length || x.errors.length);
  console.log(JSON.stringify({ pass: fail.length === 0, cases: results.length, results }, null, 2));
  process.exit(fail.length === 0 ? 0 : 1);
}
await main();

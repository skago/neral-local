#!/usr/bin/env node
// LOCAL-P0-A A-13 resilience: back/forward + degraded API (POC-only).
import { chromium } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';

const port = process.argv[2];
const origin = `http://127.0.0.1:${port}`;

async function main() {
  const browser = await chromium.launch({ headless: true });
  const results = {};

  // Back/forward across SPA routes.
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.goto(`${origin}/`, { waitUntil: 'networkidle' });
    await page.getByText('Settings', { exact: true }).click();
    await page.waitForTimeout(300);
    const settings = await page.locator('body').innerText();
    await page.goBack();
    await page.waitForTimeout(300);
    const home = await page.locator('body').innerText();
    await page.goForward();
    await page.waitForTimeout(300);
    const settingsAgain = await page.locator('body').innerText();
    results.backForward = {
      settings: /settings/i.test(settings),
      backHome: /thinking through|decisions|start/i.test(home),
      forwardSettings: /settings/i.test(settingsAgain),
    };
    await page.close();
  }

  // Degraded API: abort all /api requests; the shell must show a visible
  // retry/error state, never a blank page.
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errs = [];
    page.on('pageerror', (e) => errs.push('PAGE:' + e.message));
    await page.route('**/api/**', (route) => route.abort());
    await page.goto(`${origin}/`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(600);
    const body = await page.locator('body').innerText();
    results.degraded = {
      visible: body.trim().length > 0,
      retryVisible: /didn't load|try again|retry|failed/i.test(body),
      body: body.slice(0, 200),
      pageErrors: errs,
    };
    await page.close();
  }

  await browser.close();
  const pass = results.backForward.settings && results.backForward.backHome &&
    results.backForward.forwardSettings && results.degraded.visible && results.degraded.retryVisible;
  console.log(JSON.stringify({ pass, results }, null, 2));
  process.exit(pass ? 0 : 1);
}
await main();

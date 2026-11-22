#!/usr/bin/env node
// LOCAL-P0-A A-13/A-14 journey runner (POC-only, programmatic Playwright).
import { chromium } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';

const port = process.argv[2];
const origin = `http://127.0.0.1:${port}`;
const viewports = [{ width: 390, height: 844 }, { width: 1440, height: 900 }];
const colorSchemes = ['light', 'dark'];

async function runJourney(page, seed) {
  const errs = [];
  page.on('pageerror', (e) => errs.push('PAGE:' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
  await page.goto(`${origin}/`, { waitUntil: 'networkidle' });
  await page.locator('textarea').first().fill(seed);
  await page.getByRole('button', { name: /start on this one/i }).click();
  await page.waitForTimeout(1200);
  await page.getByRole('button', { name: /record my decision/i }).click();
  await page.waitForTimeout(300);
  const t = page.locator('textarea');
  await t.nth(0).fill('Choose the smaller team');
  await t.nth(1).fill('More ownership matters');
  await page.getByRole('button', { name: /confirm.*record as my decision/i }).click();
  await page.waitForTimeout(1000);
  await page.getByRole('button', { name: /record what.s happening now/i }).click();
  await page.waitForTimeout(300);
  await page.getByRole('button', { name: /done as decided/i }).click();
  await page.getByRole('button', { name: /it has run its course/i }).click();
  const ot = page.locator('textarea');
  await ot.nth(0).fill('Shipped the smaller project');
  await ot.nth(1).fill('Ownership mattered more');
  await page.getByRole('button', { name: /record the outcome/i }).click();
  await page.waitForTimeout(1000);
  await page.getByRole('button', { name: /see what this experience can teach us/i }).click();
  await page.waitForTimeout(1200);
  const body = await page.locator('body').innerText();
  const workspaceUrl = page.url();
  // A-14 deep-link refresh
  await page.reload({ waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  const afterReload = await page.locator('body').innerText();
  return {
    hasDecision: body.includes('Choose the smaller team'),
    hasNotFound: body.includes("Couldn't find the decision"),
    hasReview: /review/i.test(body),
    workspaceUrl,
    reloadPreserved: afterReload.includes('Choose the smaller team') && afterReload.includes('Outcome recorded'),
    errors: errs,
  };
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  const results = [];
  for (const vp of viewports) {
    for (const cs of colorSchemes) {
      const page = await browser.newPage({ viewport: vp });
      await page.emulateMedia({ colorScheme: cs });
      const r = await runJourney(page, `E2E ${vp.width}x${vp.height} ${cs}`);
      results.push({ viewport: vp, colorScheme: cs, ...r });
      await page.close();
    }
  }
  await browser.close();
  const fail = results.filter((r) => !r.hasDecision || r.hasNotFound || !r.hasReview || !r.reloadPreserved || r.errors.length);
  console.log(JSON.stringify({ pass: fail.length === 0, cases: results.length, results }, null, 2));
  process.exit(fail.length === 0 ? 0 : 1);
}
await main();

#!/usr/bin/env node
// LOCAL-P0-A A-16 candidate screenshot capture (POC-only).
// Captures deterministic Home + workspace screenshots. These are CANDIDATE
// images only; A-16 still requires an independent baseline or Owner WAIVED.
import { chromium } from '/Users/user/www.github.com/web-saas-template/node_modules/@playwright/test/index.mjs';
import { mkdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { resolve } from 'node:path';

const port = process.argv[2];
const origin = `http://127.0.0.1:${port}`;
const root = resolve('/Users/user/www.github.com/neral-local', 'docs/evidence/phase0/A-web/visual');
const viewports = [{ width: 390, height: 844 }, { width: 1440, height: 900 }];
const themes = ['light', 'dark'];
const locales = ['en', 'zh-CN', 'zh-TW'];

async function capture(page, path) {
  await page.screenshot({ path, fullPage: true });
  const bytes = await import('node:fs/promises').then((fs) => fs.readFile(path));
  return { path, sha256: createHash('sha256').update(bytes).digest('hex'), size: bytes.length };
}

async function main() {
  await mkdir(root, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const images = [];
  for (const locale of locales) {
    for (const vp of viewports) {
      for (const theme of themes) {
        const page = await browser.newPage({ viewport: vp });
        await page.addInitScript((l) => { try { localStorage.setItem('neral.a.locale', l); } catch {} }, locale);
        await page.emulateMedia({ colorScheme: theme });
        await page.goto(`${origin}/`, { waitUntil: 'networkidle' });
        await page.waitForTimeout(400);
        const name = `${locale}-${vp.width}x${vp.height}-${theme}-home.png`;
        images.push({ view: 'home', locale, viewport: vp, theme, ...(await capture(page, resolve(root, name))) });
        await page.goto(`${origin}/settings`, { waitUntil: 'networkidle' });
        await page.waitForTimeout(300);
        const sname = `${locale}-${vp.width}-${vp.height}-${theme}-settings.png`;
        images.push({ view: 'settings', locale, viewport: vp, theme, ...(await capture(page, resolve(root, sname))) });
        await page.close();
      }
    }
  }
  await browser.close();
  const manifest = { generated_at: new Date().toISOString(), images, note: 'candidate images only; independent baseline or Owner WAIVED still required for A-16' };
  await writeFile(resolve(root, 'visual-candidate-manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  console.log(JSON.stringify({ images: images.length, root }, null, 2));
}
await main();

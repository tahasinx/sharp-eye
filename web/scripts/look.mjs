// Pictures of every page: node scripts/look.mjs http://localhost:8000 folder [en|bn] [light|dark] [width]. "shots" as folder makes the landing page's pictures.
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { chromium } from '@playwright/test';
const [base, out, lang = 'en', mode = 'light', width = '1360'] = process.argv.slice(2);
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined, args: ['--no-proxy-server'] });
async function open(lang, mode, width, scale = 1) {
  const context = await browser.newContext({ viewport: { width, height: 850 }, colorScheme: mode, deviceScaleFactor: scale });
  await context.addInitScript((l) => localStorage.setItem('lang', l), lang);
  const page = await context.newPage();
  page.on('console', (m) => m.type() === 'error' && !m.location().url.includes('/shots/') && console.log(m.text().slice(0, 200)));
  page.on('pageerror', (e) => console.log('ERROR', e.message));
  return page;
}
const enter = async (page) => { await page.request.post(`${base}/api/auth/login`, { data: { email: 'inspector@demo.test', password: 'camera-demo' } }); return (await (await page.request.get(`${base}/api/products`)).json()); };
const settle = async (page) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(300); };
if (out === 'shots') {
  mkdirSync('public/shots', { recursive: true });
  for (const l of ['en', 'bn']) for (const m of ['light', 'dark']) {
    const page = await open(l, m, 1360, 1.5);
    await enter(page);
    for (const [name, path] of [['live', 'lines/1/live'], ['findings', 'findings'], ['score', 'score'], ['lines', 'lines']]) {
      await page.goto(`${base}/${path}`); await settle(page); if (name === 'live') await page.waitForSelector('.result.bad .heat', { timeout: 60000 });
      await page.screenshot({ path: '/tmp/shot.png' });
      execFileSync('convert', ['/tmp/shot.png', '-quality', '82', `public/shots/${name}-${l}-${m}.webp`]);
    }
  }
} else {
  mkdirSync(out, { recursive: true });
  const page = await open(lang, mode, Number(width));
  const shoot = async (path, name) => { await page.goto(base + path); await settle(page); const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (over > 0) console.log('too wide:', name, over); await page.screenshot({ path: `${out}/${name}-${lang}-${mode}-${width}.png`, fullPage: true }); };
  await shoot('/', 'landing'); await shoot('/login', 'login');
  await enter(page);
  for (const [path, name] of [['lines', 'lines'], ['lines/1', 'teach'], ['findings', 'findings'], ['report', 'report'], ['score', 'score'], ['settings', 'settings']]) await shoot(`/${path}`, name);
  await page.goto(`${base}/lines/1/live`); await page.waitForSelector('.result.bad .heat', { timeout: 60000 }); await page.screenshot({ path: `${out}/live-${lang}-${mode}-${width}.png`, fullPage: true });
  await page.goto(`${base}/findings`); await settle(page); await page.locator('.wall button').first().click(); await page.waitForTimeout(600); await page.screenshot({ path: `${out}/judge-${lang}-${mode}-${width}.png` });
}
await browser.close();

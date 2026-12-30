import { expect, test, type Page } from '@playwright/test';

const photos = '../sharp_eye/photos/KM-24';
test.beforeEach(({ page }) => { page.on('pageerror', (e) => { throw e; }); });
async function enter(page: Page, role: 'Inspector' | 'Viewer') {
  await page.goto('/login');
  await page.getByRole('button', { name: role }).click();
  await page.waitForURL(/lines/);
}

test('a new product is taught from photos, and the camera stops a damaged one by itself', async ({ page }) => {
  test.setTimeout(90_000);
  await enter(page, 'Inspector');
  await page.getByRole('button', { name: 'Add product' }).click();
  await page.getByLabel('Code').fill('plate-2');
  await page.getByLabel('Name').fill('Second plate');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Second plate');
  await expect(page.getByRole('button', { name: 'Teach', exact: true })).toBeDisabled();
  await page.locator('input[type=file]').setInputFiles(Array.from({ length: 14 }, (_, i) => `${photos}/good-${String(i).padStart(2, '0')}.webp`));
  await expect(page.locator('.photos li')).toHaveCount(14, { timeout: 30_000 });
  await page.getByRole('button', { name: 'Teach', exact: true }).click();
  await expect(page.getByText('Each dot is a good one')).toBeVisible({ timeout: 40_000 });
  await page.getByRole('link', { name: 'Inspect' }).click();
  await page.getByLabel('Batch').fill('E2E-1');
  await expect(page.locator('.result.bad')).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(2000); // it lies there for three seconds and is judged once
  expect(Number(await page.locator('.shift dd').first().textContent())).toBeLessThan(4);
  await page.getByRole('link', { name: 'Findings' }).click();
  await page.locator('.wall button', { hasText: 'Second plate' }).first().click();
  await page.getByLabel('What is it called?').fill('Cutter mark');
  await page.getByRole('dialog').getByRole('button', { name: 'Damaged' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('link', { name: 'Report' }).click();
  await expect(page.locator('.bars')).toContainText('Cutter mark');
});

test('the demo belt runs, and a good one that was stopped can be learned from', async ({ page }) => {
  await enter(page, 'Inspector');
  await page.goto('/lines/1/live');
  await expect(page.locator('.result.good')).toBeVisible();
  await expect(page.locator('.result.bad')).toBeVisible({ timeout: 25_000 });
  await page.getByRole('button', { name: 'Pause' }).click();
  await page.locator('.strip-list a').first().click();
  await expect(page.getByRole('dialog')).toContainText('times the limit');
  await page.getByRole('button', { name: 'It is good, learn from it' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0, { timeout: 30_000 });
  await page.goto('/score');
  await expect(page.locator('main')).toContainText('False alarms');
});

test('strictness is tried on the good ones before it is saved', async ({ page }) => {
  await enter(page, 'Inspector');
  await page.getByRole('link', { name: 'Biscuit carton label' }).click();
  await page.getByLabel('Strictness').fill('2');
  await expect(page.getByText(/it would have stopped good ones/)).toBeVisible();
  await page.getByLabel('Strictness').fill('1.1');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Saved')).toBeVisible();
});

test('a viewer sees everything and changes nothing', async ({ page }) => {
  await enter(page, 'Viewer');
  await expect(page.getByRole('link', { name: 'Inspect' })).toHaveCount(0);
  await page.goto('/lines/1/live');
  await page.waitForURL(/lines\/1$/);
  await expect(page.getByRole('button', { name: 'Teach again' })).toHaveCount(0);
  await page.goto('/findings');
  await page.locator('.wall button').first().click();
  await expect(page.getByRole('button', { name: 'It is good' })).toHaveCount(0);
});

test('every page fits a phone in Bangla', async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 375, height: 760 }, locale: 'bn-BD' })).newPage();
  const problems: string[] = [];
  page.on('console', (m) => { if (m.type() === 'error') problems.push(m.text()); });
  await page.goto('/login');
  await page.getByRole('button', { name: 'পরিদর্শক' }).click();
  await page.waitForURL(/lines/);
  for (const path of ['/', '/lines', '/lines/1', '/lines/1/live', '/findings', '/report', '/score', '/settings']) {
    await page.goto(path);
    if (!path.endsWith('live')) await page.waitForLoadState('networkidle');
    await expect(page.locator('main')).toContainText(/[\u0980-\u09ff]/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0);
  }
  expect(problems).toEqual([]);
});

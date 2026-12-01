import { test, expect } from '@playwright/test';

test('find flights', async ({ page }) => {
  await page.goto('https://blazedemo.com/');
  await page.selectOption('select[name=fromPort]', 'Paris');
  await page.selectOption('select[name=toPort]', 'London');
  await page.click('input[type=submit]');
  await expect(page).toHaveTitle('BlazeDemo - reserve');
});

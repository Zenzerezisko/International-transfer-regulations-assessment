import { expect, test } from '@playwright/test';

test('create an assessment, reload, and open the saved result', async ({ page }) => {
  await page.goto('/assessments/new');
  await page.getByLabel('Assessment title *').fill(`Browser assessment ${Date.now()}`);
  await page.getByLabel('Organisation name *').fill('Browser Test GmbH');
  await page.getByLabel('Data exporter country *').fill('Germany');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByLabel('Vendor name *').fill('Browser Test Vendor');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByLabel('Processing purpose *').fill('Browser test purpose');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByLabel('Importer / destination country *').fill('United States');
  await page.getByLabel('Exporter subject to GDPR?').selectOption('yes');
  await page.getByLabel('Personal data made available to importer?').selectOption('yes');
  await page.getByRole('button', { name: 'Continue' }).click();
  for (let i = 0; i < 3; i += 1) await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('button', { name: 'Submit assessment' }).click();
  await expect(page.getByText('Professional review required')).toBeVisible({ timeout: 20_000 });
  const resultUrl = page.url();
  await page.reload();
  await expect(page.getByText('Professional review required')).toBeVisible();
  await page.goto('/assessments');
  await expect(page.getByRole('link', { name: 'Browser Test Vendor' }).first()).toBeVisible();
  await page.goto(resultUrl);
  await expect(page.getByRole('heading', { name: 'Chapter V transfer' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Prioritised actions' })).toBeVisible();
});

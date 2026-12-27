import { expect, test } from '@playwright/test'
import { open, signIn } from './start'

test.beforeEach(({ page }) => signIn(page))

test('say what is a bill, take it back, and add one by hand', async ({ page }) => {
  await open(page, 'Insights')
  await page.getByRole('link', { name: 'Bills' }).click()
  const panel = page.getByRole('dialog')
  await page.getByRole('button', { name: 'Yes, North Hydro is a bill' }).click()
  // The message comes up where the next click goes, and stays as long as the pointer is on it.
  await expect(page.getByText('Added to your bills')).toBeVisible()
  await page.mouse.move(0, 0)
  await expect(page.getByRole('button', { name: 'North Hydro' }).filter({ hasText: '$84.00' })).toBeVisible()
  await page.getByRole('button', { name: 'No, Fernhill Gym is not a bill' }).click()
  await expect(page.getByRole('heading', { name: 'Is this a bill?' })).toBeHidden()
  await page.getByRole('listitem').filter({ hasText: 'Not a bill' }).getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByRole('button', { name: 'Yes, Fernhill Gym is a bill' })).toBeVisible()

  await page.getByRole('button', { name: 'North Hydro' }).filter({ hasText: '$84.00' }).click()
  await panel.getByLabel('Comes').click()
  await page.getByRole('option', { name: 'Every 3 months' }).click()
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(panel).toBeHidden()

  await page.getByRole('button', { name: 'Bill', exact: true }).click()
  await panel.getByLabel('Shop').fill('Nobody Knows')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(panel.getByText('There is no payment to Nobody Knows yet')).toBeVisible()
  await panel.getByLabel('Shop').fill('Fernhill Gym')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(panel).toBeHidden()
  await expect(page.getByRole('heading', { name: 'Is this a bill?' })).toBeHidden()
})

test('a large purchase is worth a look', async ({ page }) => {
  await page.getByRole('button', { name: 'Add', exact: true }).filter({ visible: true }).click()
  const panel = page.getByRole('dialog')
  await panel.getByLabel('Amount').fill('900')
  await panel.getByLabel('Where').fill('Canoe Club')
  await panel.getByRole('button', { name: 'More', exact: true }).click()
  await page.getByRole('option', { name: 'Fun' }).or(page.getByRole('button', { name: 'Fun' })).first().click()
  await panel.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(panel).toBeHidden()
  await open(page, 'Insights')
  const card = page.getByRole('link', { name: 'Canoe Club' })
  await expect(card).toContainText('Largest in Fun')
  await card.click()
  await expect(page.getByRole('button', { name: 'Show all, not only Canoe Club' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Canoe Club' }).filter({ hasText: '$900.00' })).toBeVisible()
})

test('say what an investment is worth', async ({ page }) => {
  await open(page, 'Accounts')
  await page.getByRole('link', { name: 'Index fund' }).click()
  await page.getByRole('button', { name: 'Update' }).click()
  const panel = page.getByRole('dialog')
  await panel.getByLabel('Value').fill('20000')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('$20,000.00').first()).toBeVisible()
  await expect(page.getByText(/Growth \$[56],\d00/)).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: 'Value saved' }).getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByText('$20,000.00')).toHaveCount(0)
})

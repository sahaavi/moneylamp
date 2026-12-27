import { expect, test } from '@playwright/test'
import { open, signIn } from './start'

test.beforeEach(({ page }) => signIn(page))

test('add an account, correct its balance, close it and take that back', async ({ page }) => {
  await open(page, 'Accounts')
  await page.getByRole('button', { name: 'Account', exact: true }).click()
  const panel = page.getByRole('dialog')
  await panel.getByLabel('Kind').click()
  await page.getByRole('option', { name: 'Cash' }).click()
  await expect(panel.getByLabel('Name')).toHaveValue('Cash')
  await panel.getByLabel('Balance today').fill('120')
  await panel.getByRole('button', { name: 'Add' }).click()
  await page.getByRole('link', { name: 'Cash' }).click()
  await expect(page.getByRole('heading', { name: 'Cash' })).toBeVisible()

  await page.getByRole('button', { name: 'Update' }).click()
  await panel.getByLabel('Balance today').fill('95.50')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('$95.50').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Balance updated' })).toBeVisible()

  await page.getByRole('button', { name: 'Edit' }).click()
  await panel.getByRole('button', { name: 'Close this account' }).click()
  await expect(page.getByRole('heading', { name: 'Closed' })).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: 'Closed' }).getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByRole('heading', { name: 'Balance' })).toBeVisible()
})

test('change a plan and see what is left', async ({ page }) => {
  await open(page, 'Insights')
  await page.getByRole('link', { name: 'Plan' }).click()
  const panel = page.getByRole('dialog')
  await page.getByRole('button', { name: 'Rent or mortgage' }).click()
  await panel.getByLabel('Per month').fill('1500')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('button', { name: 'Rent or mortgage' })).toContainText('$50 left')
  await expect(panel).toBeHidden()
  await page.getByRole('button', { name: 'Rent or mortgage' }).click()
  await panel.getByRole('button', { name: 'Remove from the plan' }).click()
  await expect(page.getByRole('heading', { name: 'Not in the plan' })).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: 'Removed' }).getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByRole('button', { name: 'Rent or mortgage' })).toContainText('$50 left')
})

test('plan an event and record an expense for it', async ({ page }) => {
  await page.goto('/insights/plan')
  await page.getByRole('button', { name: 'Event', exact: true }).click()
  const panel = page.getByRole('dialog')
  await panel.getByLabel('Name').fill('Moving day')
  await panel.getByLabel('Budget').fill('800')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(panel).toBeHidden()

  await page.getByRole('button', { name: 'Add', exact: true }).filter({ visible: true }).click()
  await panel.getByLabel('Amount').fill('140')
  await panel.getByLabel('Where').fill('Van rental')
  await panel.getByRole('button', { name: 'Note and more' }).click()
  await panel.getByLabel('Event').click()
  await page.getByRole('option', { name: 'Moving day' }).click()
  await panel.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(panel).toBeHidden()

  const event = page.getByRole('link', { name: 'Moving day' })
  await expect(event).toContainText('$660 left')
  await event.click()
  await expect(page.getByRole('button', { name: 'Van rental' })).toContainText('$140.00')
})

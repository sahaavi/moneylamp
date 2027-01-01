import { expect, test } from '@playwright/test'
import { open, signIn } from './start'

test.beforeEach(({ page }) => signIn(page))

test('add an expense, change it, delete it and take that back', async ({ page }, { project }) => {
  const shop = `Paper Boat ${project.name}`
  await open(page, 'Activity')
  await page.getByRole('button', { name: 'Add', exact: true }).filter({ visible: true }).click()
  await page.getByLabel('Amount').fill('18,75')
  await page.getByLabel('Where').fill(shop)
  await page.getByRole('dialog').getByRole('button', { name: 'Eating out' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Add', exact: true }).click()
  const row = page.getByRole('button', { name: shop })
  await expect(row).toContainText('$18.75')
  await expect(row).toContainText('Eating out')
  await expect(page.getByRole('dialog')).toBeHidden()

  await row.click()
  await page.getByLabel('Amount').fill('19.75')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(row).toContainText('$19.75')
  await expect(page.getByRole('dialog')).toBeHidden()

  await row.click()
  await expect(page.getByText('Changed by Robin')).toBeVisible()
  await page.getByRole('button', { name: 'Delete' }).click()
  await expect(row).toBeHidden()
  await page.getByRole('listitem').filter({ hasText: 'Deleted' }).getByRole('button', { name: 'Undo' }).click()
  await expect(row).toContainText('$19.75')
})

test('answer what the agent asked', async ({ page }, { project }) => {
  await page.getByRole('link', { name: 'to check' }).filter({ hasNotText: 'Activity' }).click()
  const question = project.name === 'desktop' ? 'Which shop is this?' : 'not final at the bank'
  await expect(page.getByText(question)).toBeVisible()
  const card = page.locator('[data-slot=card]').filter({ hasText: question })
  await card.getByRole('button', { name: 'Skip' }).click()
  await expect(card).toBeHidden()
  await page.getByRole('button', { name: 'Undo' }).first().click()
  await card.getByRole('button', { name: 'Add' }).click()
  await expect(card).toBeHidden()
  await page.getByRole('listitem').filter({ hasText: 'Added' }).getByRole('button', { name: 'Undo' }).click()
  await card.getByRole('button', { name: 'Change' }).click()
  await page.getByLabel('Where').fill(`Lemon Tree ${project.name}`)
  await page.getByRole('dialog').getByRole('button', { name: 'Eating out' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Add', exact: true }).click()
  await expect(card).toBeHidden()
  await open(page, 'Activity')
  await expect(page.getByRole('button', { name: `Lemon Tree ${project.name}` })).toContainText('Eating out')
})

test('find an entry of an earlier month', async ({ page }) => {
  await open(page, 'Activity')
  await page.getByLabel('Search').fill('cityview')
  await expect(page.getByRole('button', { name: 'Cityview Property' })).toHaveCount(6)
})

test('a closed panel gives the keyboard back, and a shop in Insights leads to its month', async ({ page }) => {
  await open(page, 'Activity')
  await page.getByRole('button', { name: 'Month before' }).click()
  const row = page.getByRole('button', { name: 'Cityview Property' })
  await row.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(row).toBeFocused()

  await open(page, 'Insights')
  await page.getByRole('button', { name: 'By shop' }).click()
  await page.getByRole('link', { name: 'Cityview Property' }).click()
  await expect(page.getByRole('button', { name: 'Cityview Property', exact: false }).first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Month before' })).toBeVisible()
  await page.getByRole('button', { name: 'Show all, not only Cityview Property' }).click()
  await expect(page.getByRole('button', { name: 'Show all, not only' })).toBeHidden()
})

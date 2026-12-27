import { expect, type Page, test } from '@playwright/test'
import { begin, connect, dialog, inviteLink, open, signUp, startGroup } from './start'

// Runs on an app where nobody has an account yet. See scripts/journeys.
const card = (page: Page, text: string) => page.locator('[data-slot=card]').filter({ hasText: text })
const row = (day: number, amount: string, description: string, category: string) =>
  ({ date: `2026-11-${String(day).padStart(2, '0')}`, amount, description, category })

test('@first someone new logs a statement, and later splits the rent with two roommates', async ({ page, browser }) => {
  test.setTimeout(120_000)
  await begin(page, 'Robin')
  await expect(page.getByRole('heading', { name: 'Connect your AI agent' })).toBeVisible()
  const ask = await connect(page)
  const statement = { name: 'november', from: '2026-11-01', to: '2026-11-30', closing: '2500' }
  const rows = [
    row(3, '64.20', 'OAK STREET GROCER 12', 'Groceries'), row(9, '18.70', 'LEMON TREE CAFE', 'Eating out'),
    row(20, '39.00', 'NORTHWIND PHONE', 'Utilities'),
  ]
  const answer = await ask('log_transactions', { account: 'Chequing', statement, rows })
  expect(answer.isError, JSON.stringify(answer)).toBe(false)
  await page.getByRole('button', { name: 'Open Home' }).click()

  // Alone, nothing says that this app can also be shared.
  for (const path of ['/', '/activity', '/activity/check', '/insights', '/insights/bills', '/accounts', '/insights/plan']) {
    await page.goto(path)
    await expect(page.locator('main h1')).toBeVisible()
    await page.waitForLoadState('networkidle')
    expect(await page.locator('body').innerText(), path).not.toMatch(/share|split|group|partner|roommate|household|owes/i)
  }
  await page.getByRole('button', { name: 'Add', exact: true }).filter({ visible: true }).first().click()
  await expect(dialog(page).getByLabel('Amount')).toBeVisible()
  await expect(dialog(page).getByLabel('Split with')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await page.goto('/activity?month=2026-11')
  await expect(page.getByRole('button', { name: 'Lemon Tree Cafe' }).or(page.getByRole('button', { name: 'LEMON TREE CAFE' }))).toContainText('$18.70')

  await startGroup(page, 'Flat', ['Sam', 'Alex'])
  const sam = await signUp(browser, 'Sam', await inviteLink(page, 'Sam'))
  await sam.getByRole('button', { name: 'Join' }).click()
  const alex = await signUp(browser, 'Alex', await inviteLink(page, 'Alex'))
  await alex.getByRole('button', { name: 'Join' }).click()
  await expect(alex.getByRole('heading', { name: 'Flat' })).toBeVisible()

  const rent = { amount: '1800', description: 'Rent', category: 'Rent or mortgage', split: {} }
  expect((await ask('log_transactions', { account: 'Chequing', rows: [rent] })).isError).toBe(false)
  await sam.getByRole('button', { name: 'Add', exact: true }).filter({ visible: true }).click()
  await dialog(sam).getByLabel('Amount').fill('90')
  await dialog(sam).getByLabel('Where').fill('Northwind Internet')
  await dialog(sam).getByLabel('Split with').click()
  await sam.getByRole('option', { name: 'Flat' }).click()
  await dialog(sam).getByRole('button', { name: 'Add', exact: true }).click()
  await expect(dialog(sam)).toBeHidden()

  // 1,800 and 90 by three: everyone sees the same, and nobody sees another one's accounts.
  await alex.goto('/')
  await expect(card(alex, 'You owe Robin')).toContainText('$630.00')
  await expect(alex.locator('main')).toContainText('$2,500')
  await open(alex, 'Activity')
  await expect(alex.getByText('Lemon Tree', { exact: false })).toHaveCount(0)
  await sam.goto('/')
  await expect(card(sam, 'You owe Robin')).toContainText('$540.00')
  await page.goto('/')
  await expect(card(page, 'Sam owes you')).toContainText('$540.00')
  await expect(card(page, 'Alex owes you')).toContainText('$630.00')
})

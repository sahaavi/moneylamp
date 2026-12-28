import { createHmac } from 'node:crypto'
import { expect, type Page, test } from '@playwright/test'
import { connect, signIn } from './start'

const PASSWORD = 'a made-up password'

/** What an authenticator app shows for this secret, now. */
function codeFor(secret: string) {
  const bits = [...secret].map((letter) => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(letter).toString(2).padStart(5, '0')).join('')
  const key = Buffer.from(bits.match(/.{8}/g)?.map((byte) => parseInt(byte, 2)) ?? [])
  const time = Buffer.alloc(8)
  time.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)))
  const hash = createHmac('sha1', key).update(time).digest()
  const start = (hash.at(-1) ?? 0) & 15
  return String((hash.readUInt32BE(start) & 0x7fffffff) % 1_000_000).padStart(6, '0')
}

async function signOut(page: Page) {
  await page.getByRole('button', { name: 'Your menu' }).filter({ visible: true }).click()
  await page.getByRole('menuitem', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
}

test.beforeEach(({ page }) => signIn(page))

test('sign in with a code, a recovery code and a passkey', async ({ page }) => {
  const panel = page.getByRole('dialog')
  await page.goto('/settings/sign-in')
  await page.getByRole('button', { name: 'Turn on' }).click()
  const secret = await panel.getByText(/^[A-Z2-7]{32}$/).innerText()
  await panel.getByLabel('Code', { exact: true }).fill(codeFor(secret))
  await panel.getByRole('button', { name: 'Turn on' }).click()
  await page.getByLabel('Your password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'Recovery codes' })).toBeVisible()
  const spare = await panel.getByRole('listitem').first().innerText()
  await panel.getByRole('button', { name: 'I have saved them' }).click()

  await signOut(page)
  await page.getByLabel('Email').fill('robin@example.com')
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByLabel('Code').fill(spare)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible()

  const device = await page.context().newCDPSession(page)
  await device.send('WebAuthn.enable')
  await device.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true,
      isUserVerified: true, automaticPresenceSimulation: true,
    },
  })
  await page.goto('/settings/sign-in')
  await page.getByRole('button', { name: 'Add', exact: true }).filter({ hasNot: page.locator('svg') }).click()
  await page.getByLabel('Your password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('Passkey, added today')).toBeVisible()
  await page.getByRole('button', { name: 'Turn off' }).click()
  await expect(page.getByRole('button', { name: 'Turn on' })).toBeVisible()

  await signOut(page)
  await page.getByRole('button', { name: 'Use a passkey' }).click()
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible()
  await page.goto('/settings/sign-in')
  await page.getByRole('button', { name: 'Remove the passkey' }).click()
  await page.getByLabel('Your password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('Passkey, added today')).toBeHidden()
})

test('connect an agent, let it write, then only read', async ({ page }) => {
  await page.goto('/settings/agents')
  await page.getByRole('button', { name: 'Connect an agent' }).click()
  await expect(page.getByText('The Claude and ChatGPT chat apps cannot reach Moneylamp.')).toBeVisible()
  const ask = await connect(page)
  const rows = [{ description: 'Night bus', amount: '4.50', category: 'Transport' }]
  expect((await ask('log_transactions', { account: 'Chequing', rows })).isError).toBe(false)
  await expect(page.getByText('Connected', { exact: true })).toBeVisible()
  await page.goto('/activity')
  await expect(page.getByRole('button', { name: 'Night bus' })).toContainText('$4.50')

  await page.goto('/settings/agents')
  await page.getByRole('button', { name: 'My agent' }).click()
  await page.getByRole('button', { name: 'Read only' }).click()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('button', { name: 'My agent' })).toContainText('Read only')
  expect((await ask('log_transactions', { account: 'Chequing', rows })).isError).toBe(true)
  await page.getByRole('button', { name: 'My agent' }).click()
  await page.getByRole('button', { name: 'Disconnect' }).click()
  await expect(page.getByRole('button', { name: 'Connect an agent' })).toBeVisible()
})

test('add a category and stop using it', async ({ page }) => {
  await page.goto('/settings/categories')
  await page.getByRole('button', { name: 'Category', exact: true }).click()
  const panel = page.getByRole('dialog')
  await panel.getByLabel('Name').fill('Dog food')
  await panel.getByRole('button', { name: 'Save' }).click()
  await expect(panel).toBeHidden()
  await page.getByRole('button', { name: 'Dog food' }).click()
  await panel.getByRole('button', { name: 'Stop using it' }).click()
  await expect(panel).toBeHidden()
  await page.getByRole('button', { name: 'Dog food' }).click()
  await expect(panel.getByRole('button', { name: 'Use it again' })).toBeVisible()
})

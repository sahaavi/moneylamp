import { type Browser, expect, type Page } from '@playwright/test'

export async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('Email').fill('robin@example.com')
  await page.getByLabel('Password').fill('a made-up password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible()
}

export async function open(page: Page, name: string) {
  await page.getByRole('navigation', { name: 'Main' }).filter({ visible: true }).getByRole('link', { name }).click()
}

export const dialog = (page: Page) => page.getByRole('dialog')

/** The three steps of someone new, up to the last one. */
export async function begin(page: Page, name: string, link = '/') {
  await page.goto(link)
  await page.getByLabel('First name').fill(name)
  await page.getByLabel('Email').fill(`${name.toLowerCase()}@example.com`)
  await page.getByLabel('Password').fill('another made-up password')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('What you record for today still changes these balances.')).toBeVisible()
  await page.getByLabel('Balance of Chequing').fill('2500')
  await page.getByRole('button', { name: 'Continue' }).click()
}

/** Someone new, on their own device, with one account. */
export async function signUp(browser: Browser, name: string, link: string) {
  const page = await (await browser.newContext()).newPage()
  await begin(page, name, link)
  await page.getByRole('button', { name: 'Later' }).click()
  return page
}

/** An agent of this person, as the app connects it. */
export async function connect(page: Page) {
  await page.getByRole('button', { name: 'Another agent' }).click()
  const text = await page.locator('pre').innerText()
  const [, url = '', token = ''] = text.match(/Address: (\S+)\nHeader: Authorization: Bearer (\S+)/) ?? []
  return async (name: string, values: object) => {
    const answer = await page.request.post(url, {
      headers: { Authorization: `Bearer ${token}` },
      data: { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: values } },
    })
    return (await answer.json()).result
  }
}

export async function startGroup(page: Page, name: string, people: string[]) {
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Split costs with someone' }).click()
  await dialog(page).getByLabel('Name').fill(name)
  for (const [index, person] of people.entries()) {
    if (index) await dialog(page).getByRole('button', { name: 'Person' }).click()
    await dialog(page).getByLabel(index ? 'And' : 'With').last().fill(person)
  }
  await dialog(page).getByRole('button', { name: 'Start' }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
}

export async function inviteLink(page: Page, name: string) {
  await page.getByRole('button', { name: 'People' }).click()
  const person = dialog(page).getByRole('listitem').filter({ hasText: name })
  await person.getByRole('button', { name: 'Invite' }).click()
  const link = await person.locator('pre').innerText()
  await page.keyboard.press('Escape')
  return link
}

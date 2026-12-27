import { afterEach, describe, expect, it, vi } from 'vitest'
import { auth, call, get } from './api'

function answer(status: number, body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe('calls to the app', () => {
  it('leaves empty values out of the address', async () => {
    const fetch = answer(200, {})
    await get('entries', { search: 'a b', account: undefined, from: '' })
    expect(fetch.mock.calls[0]?.[0]).toBe('/api/entries?search=a+b')
  })
  it('sends the safety token with every change', async () => {
    document.cookie = 'csrftoken=abc'
    const fetch = answer(200, {})
    await call('POST', 'entries', { amount: '1' })
    expect(fetch.mock.calls[0]?.[1].headers['X-CSRFToken']).toBe('abc')
  })
  it('keeps the reason and the field of a refusal', async () => {
    answer(400, { message: 'Too long.', code: 'invalid', field: 'name' })
    await expect(call('POST', 'accounts', {})).rejects.toMatchObject({ message: 'Too long.', field: 'name' })
  })
  it('says so when the app is not running', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError()))
    await expect(get('me')).rejects.toMatchObject({ code: 'offline' })
  })
  it('explains a closed sign-up and too many tries', async () => {
    answer(403, {})
    await expect(auth('POST', 'auth/signup', {})).rejects.toThrow('invite')
    answer(429, {})
    await expect(auth('POST', 'auth/login', {})).rejects.toThrow('Wait')
  })
  it('passes on the next step of a sign-in with a code', async () => {
    answer(401, { data: { flows: [{ id: 'mfa_authenticate', is_pending: true }] } })
    expect((await auth('POST', 'auth/login', {})).data.flows).toHaveLength(1)
  })
})

/** Every call to the app goes through here, so errors look the same everywhere. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly field: string

  constructor(message: string, status: number, code = '', field = '') {
    super(message)
    this.status = status
    this.code = code
    this.field = field
  }
}

function csrfToken() {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? ''
}

async function send(method: string, path: string, body?: unknown) {
  try {
    return await fetch(path, {
      method,
      credentials: 'same-origin',
      headers: {
        Accept: 'application/json',
        ...(method === 'GET' ? {} : { 'X-CSRFToken': csrfToken() }),
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('The app does not answer. Is it running?', 0, 'offline')
  }
}

export async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await send(method, `/api/${path}`, body)
  const answer = await response.json().catch(() => ({}))
  if (response.ok) return answer as T
  const message = answer.message ?? 'Something went wrong. Try again.'
  throw new ApiError(message, response.status, answer.code, answer.field)
}

type Values = Record<string, string | number | undefined>

export function get<T>(path: string, values: Values = {}) {
  const given = Object.entries(values).filter(([, value]) => value !== undefined && value !== '')
  const query = new URLSearchParams(given.map(([name, value]) => [name, String(value)]))
  return call<T>('GET', given.length ? `${path}?${query}` : path)
}

/** Sign-in and sign-up. The answer says which step comes next, also when it is not "ok". */
export async function auth(method: string, path: string, body?: unknown) {
  const response = await send(method, `/_allauth/browser/v1/${path}`, body)
  const answer = await response.json().catch(() => ({}))
  if (response.status === 401 && answer.meta?.is_authenticated) {
    throw new ApiError('Enter your password again first.', 401, 'sign_in_again')
  }
  const first = answer.errors?.[0]
  const known: Record<number, string> = {
    403: 'You need an invite link to sign up here.',
    429: 'Too many tries. Wait a minute, then try again.',
  }
  const message = first?.message ?? known[response.status]
  if (message || response.status >= 500) {
    const text = message ?? 'Something went wrong. Try again.'
    throw new ApiError(text, response.status, first?.code, first?.param)
  }
  return { ok: response.ok, status: response.status, data: answer.data ?? {}, meta: answer.meta ?? {} }
}

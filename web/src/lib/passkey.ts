import { ApiError, auth } from './api'

type Options<Name extends string, Json> = Record<Name, { publicKey: Json }>

/** Browsers tie a passkey to a name, so an address such as 192.168.1.5 does not work. */
const hasName = () => !/^[\d.]+$|:/.test(window.location.hostname)

export const canUsePasskeys = () =>
  window.isSecureContext && hasName() && typeof PublicKeyCredential !== 'undefined' && 'parseCreationOptionsFromJSON' in PublicKeyCredential

/** The browser says "not allowed" for everything, also when the person just closed its window. */
async function ask<T>(question: Promise<T | null>): Promise<T> {
  try {
    const answer = await question
    if (answer) return answer
  } catch (error) {
    if (!(error instanceof DOMException)) throw error
  }
  throw new ApiError('No passkey was used. Try again.', 400)
}

/** Answers whether new recovery codes were made, which the person should see once. */
export async function addPasskey(name: string) {
  const path = 'account/authenticators/webauthn'
  const { data } = await auth('GET', `${path}?passwordless`)
  const { creation_options: options } = data as Options<'creation_options', PublicKeyCredentialCreationOptionsJSON>
  const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(options.publicKey)
  const credential = await ask(navigator.credentials.create({ publicKey }) as Promise<PublicKeyCredential | null>)
  const { meta } = await auth('POST', path, { name, credential: credential.toJSON() })
  return Boolean(meta.recovery_codes_generated)
}

/** "login" instead of the password, "authenticate" as the second step after it. */
export async function signInWithPasskey(step: 'login' | 'authenticate') {
  const path = `auth/webauthn/${step}`
  const { data } = await auth('GET', path)
  const { request_options: options } = data as Options<'request_options', PublicKeyCredentialRequestOptionsJSON>
  const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(options.publicKey)
  const credential = await ask(navigator.credentials.get({ publicKey }) as Promise<PublicKeyCredential | null>)
  return auth('POST', path, { credential: credential.toJSON() })
}

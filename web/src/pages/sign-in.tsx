import { KeyRound } from 'lucide-react'
import { useState } from 'react'
import { Field, FormError } from '@/components/field'
import { StartFrame } from '@/components/start-frame'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { auth } from '@/lib/api'
import { canUsePasskeys, signInWithPasskey } from '@/lib/passkey'
import { useAction } from '@/lib/queries'

type Answer = Awaited<ReturnType<typeof auth>>
type Flow = { id: string; is_pending?: boolean; types?: string[] }

/** After the password, some people have a second step: a code, a passkey, or either. */
function secondStep({ ok, data }: Answer) {
  const flows: Flow[] = data.flows ?? []
  return ok ? undefined : flows.find((flow) => flow.id === 'mfa_authenticate' && flow.is_pending)
}

export function SignIn() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [step, setStep] = useState<Flow>()
  const [lockedOut, setLockedOut] = useState(false)
  const needsCode = step !== undefined
  const signIn = useAction(async () => {
    const answer = needsCode
      ? await auth('POST', 'auth/2fa/authenticate', { code })
      : await auth('POST', 'auth/login', { email, password })
    setStep(secondStep(answer))
  }, { quiet: true })
  const passkey = useAction(() => signInWithPasskey(needsCode ? 'authenticate' : 'login'), { quiet: true })
  const withKey = canUsePasskeys() && (!step || step.types?.includes('webauthn'))
  return (
    <StartFrame title="Sign in">
      <form className="grid gap-4" onSubmit={(event) => { event.preventDefault(); signIn.mutate() }}>
        {needsCode ? (
          <Field label="Code" name="code" error={signIn.error} hint="From your authenticator app, or a recovery code">
            {(parts) => (
              <Input {...parts} key="code" autoFocus required autoComplete="one-time-code"
                value={code} onChange={(event) => setCode(event.target.value)} />
            )}
          </Field>
        ) : (
          <>
            <Field label="Email" name="email" error={signIn.error}>
              {(parts) => (
                <Input {...parts} type="email" autoFocus required autoComplete="username"
                  value={email} onChange={(event) => setEmail(event.target.value)} />
              )}
            </Field>
            <Field label="Password" name="password" error={signIn.error}>
              {(parts) => (
                <Input {...parts} type="password" required autoComplete="current-password"
                  value={password} onChange={(event) => setPassword(event.target.value)} />
              )}
            </Field>
          </>
        )}
        <FormError error={signIn.error} fields={['email', 'password', 'code']} />
        <Button type="submit" size="lg" disabled={signIn.isPending}>Sign in</Button>
        {withKey && (
          <Button type="button" size="lg" variant="outline" disabled={passkey.isPending} onClick={() => passkey.mutate()}>
            <KeyRound />Use a passkey
          </Button>
        )}
        <FormError error={passkey.error} fields={[]} />
        {lockedOut ? (
          <p className="text-sm text-muted-foreground">Whoever runs this app can give you a new password. The guide explains how, under “Locked out”.</p>
        ) : (
          <Button type="button" variant="ghost" size="sm" onClick={() => setLockedOut(true)}>Locked out?</Button>
        )}
      </form>
    </StartFrame>
  )
}

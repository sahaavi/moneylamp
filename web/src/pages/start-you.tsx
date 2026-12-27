import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Field, FormError } from '@/components/field'
import { Pick } from '@/components/pick'
import { StartFrame } from '@/components/start-frame'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { auth, call } from '@/lib/api'
import { useAction } from '@/lib/queries'
import { currencyChoices, homeCurrency, timeZone } from '@/lib/region'
import type { Me } from '@/lib/types'

/** Step 1. Also finishes a sign-up that was cut off before the name was saved. */
export function StartYou({ me }: { me: Me }) {
  const go = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', password: '', currency: homeCurrency() })
  const change = (part: Partial<typeof form>) => setForm({ ...form, ...part })
  const start = useAction(async () => {
    if (!me.signed_in) await auth('POST', 'auth/signup', { email: form.email, password: form.password })
    await call('POST', 'setup', { name: form.name, home_currency: form.currency, time_zone: timeZone() })
  }, { quiet: true, done: () => go('/welcome/accounts') })
  return (
    <StartFrame title="Welcome" step={1}>
      <form className="grid gap-4" onSubmit={(event) => { event.preventDefault(); start.mutate() }}>
        <Field label="First name" name="name" error={start.error}>
          {(parts) => (
            <Input {...parts} autoFocus required maxLength={80} autoComplete="given-name"
              value={form.name} onChange={(event) => change({ name: event.target.value })} />
          )}
        </Field>
        {!me.signed_in && (
          <>
            <Field label="Email" name="email" error={start.error}>
              {(parts) => (
                <Input {...parts} type="email" required autoComplete="username"
                  value={form.email} onChange={(event) => change({ email: event.target.value })} />
              )}
            </Field>
            <Field label="Password" name="password" error={start.error} hint="8 characters or more">
              {(parts) => (
                <Input {...parts} type="password" required minLength={8} autoComplete="new-password"
                  value={form.password} onChange={(event) => change({ password: event.target.value })} />
              )}
            </Field>
          </>
        )}
        <Field label="Your currency" name="home_currency" error={start.error}>
          {(parts) => (
            <Pick {...parts} value={form.currency} choices={currencyChoices()} onPick={(currency) => change({ currency })} />
          )}
        </Field>
        <FormError error={start.error} fields={['name', 'email', 'password', 'home_currency']} />
        <Button type="submit" size="lg" disabled={start.isPending}>Continue</Button>
        {me.invited && <Button asChild variant="ghost"><Link to="/sign-in">I have an account here</Link></Button>}
      </form>
    </StartFrame>
  )
}

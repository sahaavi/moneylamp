import { KeyRound, Laptop, Lock, ShieldCheck, Smartphone, X } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Field, FormError } from '@/components/field'
import { ListRow, ROW } from '@/components/list-row'
import { Page, Section } from '@/components/page'
import { withPassword } from '@/components/password-gate'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { auth } from '@/lib/api'
import { deviceName } from '@/lib/device'
import { ago } from '@/lib/format'
import { addPasskey, canUsePasskeys } from '@/lib/passkey'
import { useAction, useDevices, useSignInMethods } from '@/lib/queries'

const TOTP = 'account/authenticators/totp'
const CODES = 'account/authenticators/recovery-codes'

function NewPassword({ close }: { close: () => void }) {
  const [form, setForm] = useState({ current_password: '', new_password: '' })
  const save = useAction(() => auth('POST', 'account/password/change', form), {
    quiet: true, done: () => { toast('Password changed. Other devices are signed out.'); close() },
  })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <Field label="Password now" name="current_password" error={save.error}>
        {(parts) => (
          <Input {...parts} type="password" required autoFocus autoComplete="current-password" value={form.current_password}
            onChange={(event) => setForm({ ...form, current_password: event.target.value })} />
        )}
      </Field>
      <Field label="New password" name="new_password" error={save.error} hint="8 characters or more">
        {(parts) => (
          <Input {...parts} type="password" required minLength={8} autoComplete="new-password" value={form.new_password}
            onChange={(event) => setForm({ ...form, new_password: event.target.value })} />
        )}
      </Field>
      <FormError error={save.error} fields={['current_password', 'new_password']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
    </form>
  )
}

/** Without these, losing the phone means losing the way in. */
function Codes({ codes, close }: { codes: string[]; close: () => void }) {
  return (
    <div className="grid gap-4 px-4 pb-6">
      <p className="text-muted-foreground">Keep these somewhere safe. Each lets you in once if you lose your phone or passkey.</p>
      <ul className="grid grid-cols-2 gap-2 rounded-lg bg-muted p-4 text-center">{codes.map((code) => <li key={code}>{code}</li>)}</ul>
      <Button size="lg" onClick={close}>I have saved them</Button>
    </div>
  )
}

function AuthenticatorApp({ secret, url, done }: { secret: string; url: string; done: () => void }) {
  const [code, setCode] = useState('')
  const save = useAction(() => withPassword(() => auth('POST', TOTP, { code })), { quiet: true, done })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <p className="text-muted-foreground">Scan this with your authenticator app, then type the code it shows.</p>
      <QRCodeSVG value={url} size={200} marginSize={3} className="justify-self-center rounded-lg" title="Code to scan" />
      <p className="text-center text-sm break-all text-muted-foreground">{secret}</p>
      <Field label="Code" name="code" error={save.error}>
        {(parts) => (
          <Input {...parts} required autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
            onChange={(event) => setCode(event.target.value)} />
        )}
      </Field>
      <FormError error={save.error} fields={['code']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Turn on</Button>
    </form>
  )
}

type Open = { name: 'password' } | { name: 'app'; secret: string; url: string } | { name: 'codes'; codes: string[] }
const TITLES = { password: 'New password', app: 'Authenticator app', codes: 'Recovery codes' }

function Devices() {
  const { data: devices = [] } = useDevices()
  const end = useAction((id: number) => auth('DELETE', 'auth/sessions', { sessions: [id] }))
  return (
    <Section title="Signed in on">
      <div>
        {devices.map(({ id, user_agent, created_at, is_current }) => (
          <ListRow key={id} icon={Laptop} name={deviceName(user_agent)} detail={is_current ? 'This device' : `Since ${ago(created_at * 1000)}`}>
            {!is_current && <Button variant="ghost" size="sm" onClick={() => end.mutate(id)}>Sign out</Button>}
          </ListRow>
        ))}
      </div>
    </Section>
  )
}

export function SignInSettings() {
  const [open, setOpen] = useState<Open | null>(null)
  const { data: methods = [] } = useSignInMethods()
  const passkeys = methods.filter((method) => method.type === 'webauthn')
  const app = methods.some(({ type }) => type === 'totp')
  const spare = methods.find((method) => method.type === 'recovery_codes')
  const close = () => setOpen(null)

  async function showCodes() {
    const { data } = await auth('GET', CODES)
    if (data.unused_codes) setOpen({ name: 'codes', codes: data.unused_codes })
  }
  const newCodes = useAction(() => withPassword(() => auth('POST', CODES, {})), {
    done: ({ data }) => setOpen({ name: 'codes', codes: data.unused_codes }),
  })
  const passkey = useAction(() => withPassword(() => addPasskey(deviceName(navigator.userAgent))), {
    done: (madeCodes) => { if (madeCodes) void showCodes() },
  })
  const dropPasskey = useAction((id: number) => withPassword(() => auth('DELETE', 'account/authenticators/webauthn', { authenticators: [id] })))
  const startApp = useAction(async () => (await auth('GET', TOTP)).meta, {
    done: ({ secret, totp_url: url }) => setOpen({ name: 'app', secret, url }),
  })
  const stopApp = useAction(() => withPassword(() => auth('DELETE', TOTP)))

  return (
    <Page title="Sign-in" back="/settings" narrow>
      <Section>
        <div>
          <Button variant="ghost" className={ROW} onClick={() => setOpen({ name: 'password' })}><ListRow icon={Lock} name="Password" go /></Button>
          {passkeys.map(({ id, name, created_at }) => (
            <ListRow key={id} icon={KeyRound} name={name} detail={`Passkey, added ${ago(created_at * 1000)}`}>
              <Button variant="ghost" size="icon" aria-label={`Remove the passkey ${name}`} onClick={() => dropPasskey.mutate(id)}><X /></Button>
            </ListRow>
          ))}
          <ListRow icon={KeyRound} name="Passkey" detail={canUsePasskeys() ? 'Your fingerprint, face or PIN' : 'Needs https, or localhost'}>
            <Button variant="outline" size="sm" disabled={!canUsePasskeys() || passkey.isPending} onClick={() => passkey.mutate()}>Add</Button>
          </ListRow>
          <ListRow icon={Smartphone} name="Authenticator app" detail={app ? 'A code after your password' : 'Off'}>
            <Button variant="outline" size="sm" onClick={() => (app ? stopApp : startApp).mutate()}>{app ? 'Turn off' : 'Turn on'}</Button>
          </ListRow>
          {spare && (
            <ListRow icon={ShieldCheck} name="Recovery codes" detail={`${spare.unused_code_count} left`}>
              <Button variant="outline" size="sm" onClick={() => newCodes.mutate()}>New codes</Button>
            </ListRow>
          )}
        </div>
      </Section>
      <Devices />
      <SideSheet title={open ? TITLES[open.name] : ''} open={open !== null} onClose={close}>
        {open?.name === 'password' && <NewPassword close={close} />}
        {open?.name === 'app' && <AuthenticatorApp secret={open.secret} url={open.url} done={() => void showCodes()} />}
        {open?.name === 'codes' && <Codes codes={open.codes} close={close} />}
      </SideSheet>
    </Page>
  )
}

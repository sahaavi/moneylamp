import { Bot, CircleUserRound, Download, KeyRound, ShieldCheck, Tag, Users } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { Field, FormError } from '@/components/field'
import { StartGroup } from '@/components/group-sheet'
import { ListRow, ROW } from '@/components/list-row'
import { Page, Section } from '@/components/page'
import { asChoices, Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { call } from '@/lib/api'
import { isoDay, shortDate } from '@/lib/format'
import { SOURCE, VERSION } from '@/lib/about'
import { useAction, useAgents, useCategories, useGroups, useSignInMethods } from '@/lib/queries'
import { currencyChoices } from '@/lib/region'
import type { Me } from '@/lib/types'

const DAY = 86_400_000

type Book = NonNullable<Me['book']>

function You({ book, close }: { book: Book; close: () => void }) {
  const [form, setForm] = useState({ name: book.name, home_currency: book.home_currency, time_zone: book.time_zone })
  const change = (part: Partial<typeof form>) => setForm({ ...form, ...part })
  const save = useAction(() => call('PUT', 'book', form), { quiet: true, done: close })
  const zones = Intl.supportedValuesOf('timeZone')
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <Field label="First name" name="name" error={save.error}>
        {(parts) => <Input {...parts} required maxLength={80} value={form.name} onChange={(event) => change({ name: event.target.value })} />}
      </Field>
      <Field label="Your currency" name="home_currency" error={save.error} hint={book.currency_locked ? 'Fixed since your first entry' : undefined}>
        {(parts) => (
          <Pick {...parts} value={form.home_currency} disabled={book.currency_locked} onPick={(home_currency) => change({ home_currency })}
            choices={currencyChoices()} />
        )}
      </Field>
      <Field label="Time zone" name="time_zone" error={save.error}>
        {(parts) => (
          <Pick {...parts} value={form.time_zone} onPick={(time_zone) => change({ time_zone })}
            choices={asChoices(zones.includes(form.time_zone) ? zones : [form.time_zone, ...zones])} />
        )}
      </Field>
      <FormError error={save.error} fields={['name', 'home_currency', 'time_zone']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
    </form>
  )
}

/** It runs by itself. When it stops, this is where it shows. */
function backupDetail(last?: string | null) {
  if (!last) return 'None yet'
  return `${last < isoDay(new Date(Date.now() - 2 * DAY)) ? 'Stopped? ' : ''}Last on ${shortDate(last)}`
}

/** "How is it set up?" */
export function Settings({ me }: { me: Me }) {
  const [editing, setEditing] = useState(false)
  const [sharing, setSharing] = useState(false)
  const { data: groups = [] } = useGroups()
  const { data: agents } = useAgents()
  const { data: categories = [] } = useCategories()
  const { data: methods = [] } = useSignInMethods()
  if (!me.book) return null
  const passkeys = methods.filter(({ type }) => type === 'webauthn').length
  const secured = [
    'Password', passkeys > 0 && `${passkeys} ${passkeys > 1 ? 'passkeys' : 'passkey'}`, methods.some(({ type }) => type === 'totp') && 'codes',
  ]
  const pages = [
    { to: '/settings/agents', icon: Bot, name: 'AI agents', detail: agents && (agents.map(({ name }) => name).join(', ') || 'None connected') },
    { to: '/settings/categories', icon: Tag, name: 'Categories', detail: `${categories.filter(({ hidden }) => !hidden).length} in use` },
    { to: '/settings/sign-in', icon: KeyRound, name: 'Sign-in', detail: secured.filter(Boolean).join(', ') },
  ]
  return (
    <Page title="Settings" narrow>
      <Section>
        <div>
          <Button variant="ghost" className={ROW} onClick={() => setEditing(true)}>
            <ListRow icon={CircleUserRound} name={me.book.name} detail={`${me.book.home_currency}, ${me.book.time_zone.replaceAll('_', ' ')}`} go />
          </Button>
          <Button variant="ghost" className={ROW} onClick={() => setSharing(true)}>
            <ListRow icon={Users} name="Split costs with someone" detail={groups.length ? 'Start another group' : 'Start a group'} go />
          </Button>
          {pages.map(({ to, ...row }) => <Link key={to} to={to} className={ROW}><ListRow {...row} go /></Link>)}
          <ListRow icon={ShieldCheck} name="Daily backup" detail={backupDetail(me.last_backup)} />
          <a href="/api/export.csv" download className={ROW}><ListRow icon={Download} name="Download everything" detail="A table for a spreadsheet" /></a>
        </div>
      </Section>
      <p className="text-center text-sm text-muted-foreground">
        Moneylamp {VERSION} · <a className="underline" href={SOURCE} target="_blank" rel="noreferrer">Source code</a>
      </p>
      <SideSheet title="You" open={editing} onClose={() => setEditing(false)}><You book={me.book} close={() => setEditing(false)} /></SideSheet>
      <StartGroup open={sharing} close={() => setSharing(false)} />
    </Page>
  )
}

import { useState } from 'react'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ACCOUNT_KINDS, accountKind } from '@/lib/accounts'
import { call } from '@/lib/api'
import { isoDay, money } from '@/lib/format'
import { useAction, useHome } from '@/lib/queries'
import { currencyChoices } from '@/lib/region'
import type { Account, AccountKind, Changed } from '@/lib/types'
import { offerUndo, undoAction } from '@/lib/undo'

const KINDS = ACCOUNT_KINDS.map(({ kind, name }) => ({ value: kind, name }))

function KindField({ kind, onPick }: { kind: AccountKind; onPick: (kind: AccountKind) => void }) {
  return (
    <Field label="Kind">
      {(parts) => <Pick {...parts} value={kind} choices={KINDS} onPick={(next) => onPick(next as AccountKind)} />}
    </Field>
  )
}

function NameField({ name, error, onChange }: { name: string; error: Error | null; onChange: (name: string) => void }) {
  return (
    <Field label="Name" name="name" error={error}>
      {(parts) => <Input {...parts} required maxLength={80} value={name} onChange={(event) => onChange(event.target.value)} />}
    </Field>
  )
}

function NewAccount({ home, close }: { home: string; close: () => void }) {
  const [form, setForm] = useState({ kind: 'chequing' as AccountKind, name: accountKind('chequing').name, balance: '', currency: home, rate: '' })
  const change = (part: Partial<typeof form>) => setForm({ ...form, ...part })
  const { rate, balance, ...rest } = form
  const foreign = form.currency !== home
  const add = useAction(
    () => call('POST', 'accounts', { ...rest, ...(balance && { balance }), ...(foreign && rate && { rate }) }),
    { quiet: true, done: close },
  )
  const pickKind = (kind: AccountKind) =>
    change({ kind, name: form.name === accountKind(form.kind).name ? accountKind(kind).name : form.name })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); add.mutate() }}>
      <KindField kind={form.kind} onPick={pickKind} />
      <NameField name={form.name} error={add.error} onChange={(name) => change({ name })} />
      <Field label={accountKind(form.kind).owed ? 'You owe today' : 'Balance today'} name="balance" error={add.error}
        hint="What you record for today still changes it">
        {(parts) => (
          <MoneyInput {...parts} currency={form.currency} value={balance} onChange={(event) => change({ balance: event.target.value })} />
        )}
      </Field>
      <Field label="Currency" name="currency" error={add.error}>
        {(parts) => (
          <Pick {...parts} value={form.currency} onPick={(currency) => change({ currency })}
            choices={currencyChoices()} />
        )}
      </Field>
      {foreign && (
        <Field label={`1 ${form.currency} is worth`} name="rate" error={add.error}>
          {(parts) => <MoneyInput {...parts} required currency={home} value={rate} onChange={(event) => change({ rate: event.target.value })} />}
        </Field>
      )}
      <FormError error={add.error} fields={['name', 'balance', 'currency', 'rate']} />
      <Button type="submit" size="lg" disabled={add.isPending}>Add</Button>
    </form>
  )
}

export function AddAccount({ home, open, close }: { home: string; open: boolean; close: () => void }) {
  return <SideSheet title="Add an account" open={open} onClose={close}><NewAccount home={home} close={close} /></SideSheet>
}

function Edit({ account, close }: { account: Account; close: () => void }) {
  const [name, setName] = useState(account.name)
  const [kind, setKind] = useState(account.kind)
  const send = (body: object) => call('PATCH', `accounts/${account.id}`, body)
  const save = useAction(() => send({ name, kind }), { quiet: true, done: close })
  const shut = useAction((closed: boolean) => send({ closed }), {
    done: (_, closed) => { if (closed) offerUndo('Closed', () => send({ closed: false })); close() },
  })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <NameField name={name} error={save.error} onChange={setName} />
      <KindField kind={kind} onPick={setKind} />
      <FormError error={save.error} fields={['name']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      <Button type="button" variant="ghost" onClick={() => shut.mutate(!account.closed)}>
        {account.closed ? 'Open it again' : 'Close this account'}
      </Button>
    </form>
  )
}

export function EditAccount({ account, open, close }: { account: Account; open: boolean; close: () => void }) {
  return <SideSheet title="Edit account" open={open} onClose={close}><Edit account={account} close={close} /></SideSheet>
}

function Balance({ account, close }: { account: Account; close: () => void }) {
  const [balance, setBalance] = useState('')
  const [date, setDate] = useState(isoDay())
  const home = useHome()
  const invested = account.kind === 'investment'
  const save = useAction(() => call<Changed>('POST', `accounts/${account.id}/balance`, { balance, date }), {
    quiet: true,
    done: ({ action }) => { offerUndo(invested ? 'Value saved' : 'Balance saved', undoAction(action)); close() },
  })
  const hint = `Here it says ${money(account.balance, account.currency, home)}. The difference is ${invested ? 'growth. Add deposits as transfers' : 'not spending'}.`
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <Field label={invested ? 'Value' : account.owed ? 'You owe today' : 'Balance today'} name="balance" error={save.error} hint={hint}>
        {(parts) => (
          <MoneyInput {...parts} required autoFocus currency={account.currency}
            className="h-14 text-3xl font-semibold md:text-3xl" value={balance} onChange={(event) => setBalance(event.target.value)} />
        )}
      </Field>
      {invested && (
        <Field label="On" name="date" error={save.error}>
          {(parts) => <Input {...parts} type="date" required max={isoDay()} value={date} onChange={(event) => setDate(event.target.value)} />}
        </Field>
      )}
      <FormError error={save.error} fields={invested ? ['balance', 'date'] : ['balance']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
    </form>
  )
}

export function UpdateBalance({ account, open, close }: { account: Account; open: boolean; close: () => void }) {
  return <SideSheet title={account.kind === 'investment' ? 'Update value' : 'Update balance'} open={open} onClose={close}><Balance account={account} close={close} /></SideSheet>
}

import { type ReactNode, useState } from 'react'
import { CategoryPicker } from '@/components/category-picker'
import { EventPick } from '@/components/event-pick'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { asChoices, Pick } from '@/components/pick'
import { SplitLines } from '@/components/split-lines'
import { SplitWith } from '@/components/split-with'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api'
import type { EntryValues, Kind } from '@/lib/entry-values'
import { isoDay } from '@/lib/format'
import { useAccounts, useCategories, useEvents, useGroups, useRules } from '@/lib/queries'

const KINDS: [Kind, string][] = [['expense', 'Expense'], ['income', 'Income'], ['transfer', 'Transfer'], ['refund', 'Refund']]
const FIELDS = ['amount', 'account', 'to_account', 'to_amount', 'home_amount', 'date', 'merchant', 'note', 'event', 'split', 'paid_by']

/** One form for a new entry, for a change, and for fixing a row the agent was not sure about. */
// oxlint-disable-next-line complexity -- eleven fields that depend on each other
export function EntryForm({ start, save, error, saving, label, fixedAccount, recorded, children }: {
  start: EntryValues
  save: (values: EntryValues) => void
  error: Error | null
  saving: boolean
  label: string
  fixedAccount?: boolean
  /** It is in the app already, so what the form shows is what was saved. */
  recorded?: boolean
  children?: ReactNode
}) {
  const [values, setValues] = useState(start)
  const [more, setMore] = useState(Boolean(start.note || start.lines || start.event))
  const { data: accounts } = useAccounts()
  const { data: categories = [] } = useCategories()
  const { data: rules = [] } = useRules()
  const { data: events = [] } = useEvents()
  const { data: groups = [] } = useGroups()
  const change = (part: Partial<EntryValues>) => setValues((now) => ({ ...now, ...part }))

  /** A new amount needs a new worth, unless that was typed just now. */
  const changeAmount = (amount: string) =>
    change({ amount, ...(values.home_amount === start.home_amount && { home_amount: '' }) })

  const open = accounts?.accounts.filter(({ closed, kind, name }) => (!closed && kind !== 'group') || name === start.account || name === start.to_account) ?? []
  const names = asChoices(open.map(({ name }) => name))
  const currencyOf = (name: string) => open.find((account) => account.name === name)?.currency ?? accounts?.currency ?? ''
  const { kind, account, to_account, lines, split } = values
  const splits = kind === 'expense' || kind === 'refund'
  const paidByOther = splits && split !== null && split.paid_by !== 'me'
  const currency = (paidByOther && groups.find(({ id }) => id === split.group)?.currency) || currencyOf(account)
  const transfer = kind === 'transfer'
  const trips = events.filter(({ name, hidden }) => !hidden || name === start.event)
  const during = trips.some(({ from, to }) => from && to && from <= values.date && values.date <= to)
  const side = kind === 'income' ? 'income' : 'expense'
  const refused = error instanceof ApiError ? error.field : ''
  const remembered = rules.find(({ when }) => when === values.merchant.trim().toLowerCase())?.category
  const category = values.category ?? (recorded ? null : (remembered ?? null))
  const foreign = !transfer && !paidByOther && currency !== accounts?.currency
  const askWorth = refused === 'home_amount' || (foreign && (more || start.home_amount !== ''))

  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save(values) }}>
      <Tabs value={kind} onValueChange={(next) => change({ kind: next as Kind, category: null, lines: null, split: next === 'expense' || next === 'refund' ? split : null })}>
        <TabsList className="w-full">
          {KINDS.map(([value, name]) => <TabsTrigger key={value} value={value}>{name}</TabsTrigger>)}
        </TabsList>
      </Tabs>
      <Field label="Amount" name="amount" error={error}>
        {(parts) => (
          <MoneyInput {...parts} required autoFocus={!start.amount} currency={currency} className="h-14 text-3xl font-semibold md:text-3xl"
            value={values.amount} onChange={(event) => changeAmount(event.target.value)} />
        )}
      </Field>
      {!transfer && (
        <Field label={kind === 'income' ? 'From' : 'Where'} name="merchant" error={error}>
          {(parts) => (
            <Input {...parts} maxLength={120} autoComplete="off" value={values.merchant}
              onChange={(event) => change({ merchant: event.target.value })} />
          )}
        </Field>
      )}
      {!transfer && !lines && <CategoryPicker kind={side} value={category} onPick={(name) => change({ category: name })} />}
      {lines && (
        <SplitLines lines={lines} currency={currency} names={categories.filter((one) => one.kind === side && !one.hidden).map(({ name }) => name)}
          onChange={(next) => change(next.length > 1 ? { lines: next } : { lines: null, category: next[0]?.category ?? null })} />
      )}
      <div className="grid grid-cols-2 gap-3">
        {!paidByOther && (
          <Field label={transfer ? 'From' : 'Account'} name="account" error={error}>
            {(parts) => <Pick {...parts} value={account} choices={names} disabled={fixedAccount && !transfer} onPick={(name) => change({ account: name, to_amount: '', home_amount: '' })} />}
          </Field>
        )}
        {transfer && (
          <Field label="To" name="to_account" error={error}>
            {(parts) => <Pick {...parts} value={to_account} choices={names} onPick={(name) => change({ to_account: name, to_amount: '' })} />}
          </Field>
        )}
        <Field label="Date" name="date" error={error}>
          {(parts) => (
            <Input {...parts} type="date" required max={start.date > isoDay() ? undefined : isoDay()} value={values.date}
              onChange={(event) => change({ date: event.target.value })} />
          )}
        </Field>
        {transfer && to_account && currencyOf(to_account) !== currency && (
          <Field label="Arrived" name="to_amount" error={error}>
            {(parts) => (
              <MoneyInput {...parts} required currency={currencyOf(to_account)} value={values.to_amount}
                onChange={(event) => change({ to_amount: event.target.value })} />
            )}
          </Field>
        )}
        {askWorth && (
          <Field label={`Worth in ${accounts?.currency}`} name="home_amount" error={error}>
            {(parts) => (
              <MoneyInput {...parts} currency={accounts?.currency ?? ''} placeholder="" value={values.home_amount}
                onChange={(event) => change({ home_amount: event.target.value })} />
            )}
          </Field>
        )}
      </div>
      {splits && !lines && groups.length > 0 && (
        <SplitWith split={split} groups={groups} onlyMe={fixedAccount} error={error} onChange={(next) => change({ split: next })} />
      )}
      {!transfer && trips.length > 0 && (more || during) && (
        <EventPick value={values.event} names={trips.map(({ name }) => name)} error={error} onPick={(event) => change({ event })} />
      )}
      {more ? (
        <Field label="Note" name="note" error={error}>
          {(parts) => <Input {...parts} maxLength={500} value={values.note} onChange={(event) => change({ note: event.target.value })} />}
        </Field>
      ) : (
        <Button type="button" variant="ghost" size="sm" className="justify-self-start" onClick={() => setMore(true)}>Note and more</Button>
      )}
      {more && !transfer && !lines && !split && (
        <Button type="button" variant="ghost" size="sm" className="justify-self-start"
          onClick={() => change({ lines: [{ category, amount: '' }, { category: null, amount: '' }] })}>
          Split over categories
        </Button>
      )}
      <FormError error={error} fields={FIELDS} />
      <Button type="submit" size="lg" disabled={saving}>{label}</Button>
      {children}
    </form>
  )
}

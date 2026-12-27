import { useState } from 'react'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { asChoices, Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ownAccounts } from '@/lib/accounts'
import { call } from '@/lib/api'
import { isoDay } from '@/lib/format'
import { useAccounts, useAction } from '@/lib/queries'
import { myPayments, otherOf } from '@/lib/shared'
import type { Changed, Group } from '@/lib/types'
import { offerUndo, undoAction } from '@/lib/undo'

type Direction = 'i_paid' | 'they_paid'

/** What is open between two people, ready to be recorded as paid. */
function open(group: Group, person: string) {
  const payment = myPayments(group).find((one) => otherOf(one) === person)
  return { person, amount: payment?.amount ?? '', direction: (payment?.me === 'pays' ? 'i_paid' : 'they_paid') as Direction }
}

function Settle({ group, accounts, close }: { group: Group; accounts: string[]; close: () => void }) {
  const others = group.people.filter(({ me }) => !me).map(({ name }) => name)
  const first = myPayments(group)[0]
  const [form, setForm] = useState({ ...open(group, first ? otherOf(first) : (others[0] ?? '')), account: accounts[0] ?? '', date: isoDay() })
  const change = (part: Partial<typeof form>) => setForm({ ...form, ...part })
  const save = useAction(() => call<Changed>('POST', 'groups/settle', { ...form, group: group.id }), {
    quiet: true,
    done: ({ action }) => { offerUndo('Settled', undoAction(action)); close() },
  })
  const { person, amount, direction, account, date } = form
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      {others.length > 1 && (
        <Field label="With" name="person" error={save.error}>
          {(parts) => <Pick {...parts} value={person} choices={asChoices(others)} onPick={(next) => change(open(group, next))} />}
        </Field>
      )}
      <Tabs value={direction} onValueChange={(next) => change({ direction: next as Direction })}>
        <TabsList className="w-full">
          <TabsTrigger value="they_paid">{person} paid you</TabsTrigger>
          <TabsTrigger value="i_paid">You paid {person}</TabsTrigger>
        </TabsList>
      </Tabs>
      <Field label="Amount" name="amount" error={save.error}>
        {(parts) => (
          <MoneyInput {...parts} required currency={group.currency} className="h-14 text-3xl font-semibold md:text-3xl"
            value={amount} onChange={(event) => change({ amount: event.target.value })} />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label={direction === 'i_paid' ? 'From' : 'To'} name="account" error={save.error}
          hint={accounts.length ? undefined : `Needs an account in ${group.currency}`}>
          {(parts) => <Pick {...parts} value={account} choices={asChoices(accounts)} onPick={(next) => change({ account: next })} />}
        </Field>
        <Field label="Date" name="date" error={save.error}>
          {(parts) => <Input {...parts} type="date" required max={isoDay()} value={date} onChange={(event) => change({ date: event.target.value })} />}
        </Field>
      </div>
      <FormError error={save.error} fields={['person', 'amount', 'account', 'date']} />
      <Button type="submit" size="lg" disabled={save.isPending || !account}>Record</Button>
    </form>
  )
}

export function SettleSheet({ group, open: shown, close }: { group: Group; open: boolean; close: () => void }) {
  const { data } = useAccounts()
  const accounts = ownAccounts(data?.accounts ?? []).filter(({ currency }) => currency === group.currency)
  return (
    <SideSheet title="Settle up" open={shown} onClose={close}>
      {data && <Settle group={group} accounts={accounts.map(({ name }) => name)} close={close} />}
    </SideSheet>
  )
}

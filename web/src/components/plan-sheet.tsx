import { useState } from 'react'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { asChoices, Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { call } from '@/lib/api'
import { addMonths, monthName, wholeMoney } from '@/lib/format'
import { useAction, useCategories, useSummary } from '@/lib/queries'
import type { Plan, PlanRow } from '@/lib/types'
import { offerUndo } from '@/lib/undo'

function Choice({ label, on, onChange }: { label: string; on: boolean; onChange: (on: boolean) => void }) {
  return <Label className="flex justify-between gap-3 font-normal">{label}<Switch checked={on} onCheckedChange={onChange} /></Label>
}

/** `name` is empty when the category is still to be chosen. */
function PlanForm({ plan, name, row, close }: { plan: Plan; name: string; row?: PlanRow; close: () => void }) {
  const [category, setCategory] = useState(name)
  const [amount, setAmount] = useState(row?.amount ?? '')
  const [carry, setCarry] = useState(row?.carry ?? false)
  const [once, setOnce] = useState(false)
  const { data: categories = [] } = useCategories()
  const earlier = addMonths(plan.month, -1)
  const { data: before } = useSummary({ period: earlier, by: 'category', limit: 100 })
  const send = (body: object) => call<{ undo: object }>('PUT', 'plan', { category, month: plan.month, only_month: once, ...body })
  const save = useAction(() => send({ amount, carry }), { quiet: true, done: close })
  const remove = useAction(() => send({ amount: null }), {
    done: ({ undo }) => { offerUndo('Removed from the plan', () => call('POST', 'plan/undo', undo)); close() },
  })
  const planned = plan.rows.map((one) => one.category)
  const free = categories.filter((one) => one.kind === 'expense' && !one.hidden && !planned.includes(one.name))
  const usual = before?.rows.find((one) => one.name === category)?.amount
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      {!name && (
        <Field label="Category" name="category" error={save.error}>
          {(parts) => <Pick {...parts} value={category} placeholder="Choose" onPick={setCategory} choices={asChoices(free.map((one) => one.name))} />}
        </Field>
      )}
      <Field label="Per month" name="amount" error={save.error}
        hint={usual && `${wholeMoney(usual, plan.currency)} in ${monthName(earlier)}`}>
        {(parts) => (
          <MoneyInput {...parts} required autoFocus={Boolean(name) && !row} currency={plan.currency} className="h-14 text-3xl font-semibold md:text-3xl"
            value={amount} onChange={(event) => setAmount(event.target.value)} />
        )}
      </Field>
      <Choice label="Move what is left to the next month" on={carry} onChange={setCarry} />
      <Choice label={`Only for ${monthName(plan.month)}`} on={once} onChange={setOnce} />
      <FormError error={save.error} fields={name ? ['amount'] : ['category', 'amount']} />
      <Button type="submit" size="lg" disabled={save.isPending || !category}>Save</Button>
      {row && <Button type="button" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>Remove from the plan</Button>}
    </form>
  )
}

export function PlanSheet({ plan, name, close }: { plan: Plan; name: string | null; close: () => void }) {
  return (
    <SideSheet title={name || 'Add to the plan'} open={name !== null} onClose={close}>
      <PlanForm plan={plan} name={name ?? ''} row={plan.rows.find((row) => row.category === name)} close={close} />
    </SideSheet>
  )
}

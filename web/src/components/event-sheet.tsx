import { useState } from 'react'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { call } from '@/lib/api'
import { useAction } from '@/lib/queries'
import type { BookEvent } from '@/lib/types'

function EventForm({ event, currency, close }: { event?: BookEvent; currency: string; close: () => void }) {
  const [form, setForm] = useState({
    name: event?.name ?? '', from: event?.from ?? '', to: event?.to ?? '', budget: event?.budget ?? '', in_plan: event?.in_plan ?? false,
  })
  const change = (part: Partial<typeof form>) => setForm({ ...form, ...part })
  const send = (body: object) => (event ? call('PATCH', `events/${event.id}`, body) : call('POST', 'events', body))
  const save = useAction(
    () => send({ ...form, from: form.from || null, to: form.to || null, budget: form.budget || null }),
    { quiet: true, done: close },
  )
  const hide = useAction(() => send({ hidden: !event?.hidden }), { done: close })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(submit) => { submit.preventDefault(); save.mutate() }}>
      <Field label="Name" name="name" error={save.error}>
        {(parts) => (
          <Input {...parts} required autoFocus={!event} maxLength={60} placeholder="Weekend in Tofino" value={form.name}
            onChange={(input) => change({ name: input.target.value })} />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="From" name="from" error={save.error}>
          {(parts) => <Input {...parts} type="date" value={form.from} onChange={(input) => change({ from: input.target.value })} />}
        </Field>
        <Field label="To" name="to" error={save.error}>
          {(parts) => <Input {...parts} type="date" min={form.from} value={form.to} onChange={(input) => change({ to: input.target.value })} />}
        </Field>
      </div>
      <Field label="Budget" name="budget" error={save.error}>
        {(parts) => <MoneyInput {...parts} currency={currency} value={form.budget} onChange={(input) => change({ budget: input.target.value })} />}
      </Field>
      <Label className="flex justify-between gap-3 font-normal">
        Also count it in the monthly plan<Switch checked={form.in_plan} onCheckedChange={(in_plan) => change({ in_plan })} />
      </Label>
      <FormError error={save.error} fields={['name', 'from', 'to', 'budget']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      {event && <Button type="button" variant="ghost" onClick={() => hide.mutate()}>{event.hidden ? 'Show it again' : 'Hide this event'}</Button>}
    </form>
  )
}

export function EventSheet({ event, currency, open, close }: {
  event?: BookEvent
  currency: string
  open: boolean
  close: () => void
}) {
  return (
    <SideSheet title={event ? 'Edit event' : 'New event'} open={open} onClose={close}>
      <EventForm event={event} currency={currency} close={close} />
    </SideSheet>
  )
}

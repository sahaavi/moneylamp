import { Users } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Field, FormError } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { Section } from '@/components/page'
import { Button } from '@/components/ui/button'
import { call } from '@/lib/api'
import { useAction, useMe } from '@/lib/queries'

/** Someone keeps a place in a group for this person. */
export function Invitation() {
  const go = useNavigate()
  const { data: me } = useMe()
  const [rate, setRate] = useState('')
  const join = useAction(() => call<{ id: number }>('POST', 'groups/join', { rate: rate || null }), {
    quiet: true, done: ({ id }) => go(`/shared/${id}`),
  })
  const decline = useAction(() => call('POST', 'groups/decline'))
  if (!me?.invitation || !me.book) return null
  const { group, currency, from } = me.invitation
  const home = me.book.home_currency
  return (
    <Section>
      <form className="flex flex-wrap items-end gap-3 px-4" onSubmit={(event) => { event.preventDefault(); join.mutate() }}>
        <span aria-hidden className="grid size-9 shrink-0 place-items-center self-center rounded-full bg-accent text-accent-foreground"><Users className="size-4" /></span>
        <div className="min-w-40 grow self-center">
          <p className="font-medium">Split costs in {group}</p>
          <p className="text-sm text-muted-foreground">{from} invites you. Nobody sees your accounts.</p>
        </div>
        {currency !== home && (
          <div className="w-36">
            <Field label={`1 ${currency} is`} name="rate" error={join.error}>
              {(parts) => <MoneyInput {...parts} required currency={home} value={rate} onChange={(event) => setRate(event.target.value)} />}
            </Field>
          </div>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={join.isPending}>Join</Button>
          <Button type="button" variant="ghost" disabled={decline.isPending} onClick={() => decline.mutate()}>No, thanks</Button>
        </div>
      </form>
      <div className="px-4 empty:hidden"><FormError error={join.error} fields={['rate']} /></div>
    </Section>
  )
}

import { useState } from 'react'
import { Link } from 'react-router'
import { Field, FormError } from '@/components/field'
import { Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { EVERY, sayBill } from '@/lib/bills'
import { activityLink } from '@/lib/links'
import { useAction } from '@/lib/queries'
import type { Bill, Every } from '@/lib/types'
import { offerUndo } from '@/lib/undo'

function BillForm({ bill, close }: { bill?: Bill; close: () => void }) {
  const [shop, setShop] = useState(bill?.shop ?? '')
  const [every, setEvery] = useState<Every>(bill?.every ?? 'month')
  const save = useAction(() => sayBill(shop, every), { quiet: true, done: close })
  const remove = useAction(() => sayBill(shop, 'never'), {
    done: () => { offerUndo('Not a bill', () => sayBill(shop, bill?.every ?? null)); close() },
  })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      {!bill && (
        <Field label="Shop" name="shop" error={save.error}>
          {(parts) => <Input {...parts} required autoFocus maxLength={120} autoComplete="off" value={shop} onChange={(event) => setShop(event.target.value)} />}
        </Field>
      )}
      <Field label="Comes" name="every" error={save.error}>
        {(parts) => <Pick {...parts} value={every} choices={EVERY} onPick={(next) => setEvery(next as Every)} />}
      </Field>
      <FormError error={save.error} fields={bill ? ['every'] : ['shop', 'every']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      {bill && <Button asChild variant="outline"><Link to={activityLink({ shop: bill.name })}>See payments</Link></Button>}
      {bill && <Button type="button" variant="ghost" onClick={() => remove.mutate()}>Not a bill</Button>}
    </form>
  )
}

export function BillSheet({ bill, open, close }: { bill?: Bill; open: boolean; close: () => void }) {
  return <SideSheet title={bill?.name ?? 'Add a bill'} open={open} onClose={close}><BillForm bill={bill} close={close} /></SideSheet>
}

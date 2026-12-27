import { Check, Plus, Receipt, X } from 'lucide-react'
import { useState } from 'react'
import { BillSheet } from '@/components/bill-sheet'
import { InsightTabs } from '@/components/link-tabs'
import { ListRow, ROW } from '@/components/list-row'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { everyName, sayBill } from '@/lib/bills'
import { money, shortDate } from '@/lib/format'
import { useAction, useBills } from '@/lib/queries'
import type { Bill } from '@/lib/types'
import { offerUndo } from '@/lib/undo'
import { useMonth } from '@/pages/insights'

function detailOf({ next, last, before, currency }: Bill, home: string) {
  const when = next ? shortDate(next) : `Stopped? Last on ${shortDate(last)}`
  return before ? `${when} · was ${money(before, currency, home)}` : when
}

function Found({ found, home }: { found: Bill[]; home: string }) {
  const say = useAction(({ bill, yes }: { bill: Bill; yes: boolean }) => sayBill(bill.shop, yes ? bill.every : 'never'), {
    done: (_, { bill, yes }) => offerUndo(yes ? 'Added to your bills' : 'Not a bill', () => sayBill(bill.shop, null)),
  })
  if (!found.length) return null
  return (
    <Section title="Is this a bill?">
      <div>
        {found.map((bill) => (
          <ListRow key={bill.shop} name={bill.name} detail={`${money(bill.amount, bill.currency, home)} · ${everyName(bill.every).toLowerCase()}`}>
            <Button variant="outline" size="sm" aria-label={`No, ${bill.name} is not a bill`} onClick={() => say.mutate({ bill, yes: false })}><X />No</Button>
            <Button size="sm" aria-label={`Yes, ${bill.name} is a bill`} onClick={() => say.mutate({ bill, yes: true })}><Check />Yes</Button>
          </ListRow>
        ))}
      </div>
    </Section>
  )
}

/** "What comes?" */
export function BillsPage() {
  const [month] = useMonth()
  const [open, setOpen] = useState<Bill | 'new' | null>(null)
  const { data, error, refetch } = useBills()
  const none = data && !data.bills.length && !data.found.length
  return (
    <Page title="Insights" action={<Button variant="outline" onClick={() => setOpen('new')}><Plus />Bill</Button>}>
      <InsightTabs month={month} />
      {error && <Failed error={error} retry={refetch} />}
      {!data && !error && <Loading />}
      {none && (
        <Section><Empty icon={Receipt} title={data.enough_history ? 'No bills found' : 'Not enough history yet'}>
          {!data.enough_history && <p className="text-sm text-muted-foreground">Bills show up after two or three months.</p>}
        </Empty></Section>
      )}
      {data && !none && (
        <div className="grid items-start gap-5 md:grid-cols-2">
          <Section title="Bills in a month">
            <Money amount={data.monthly} currency={data.currency} whole size="figure" className="px-4" />
            <div>
              {data.bills.map((bill) => (
                <Button key={bill.shop} variant="ghost" className={ROW} onClick={() => setOpen(bill)}>
                  <ListRow icon={Receipt} name={bill.name} detail={detailOf(bill, data.currency)}><Money amount={bill.amount} currency={bill.currency} /></ListRow>
                </Button>
              ))}
            </div>
          </Section>
          <Found found={data.found} home={data.currency} />
        </div>
      )}
      <BillSheet key={typeof open === 'object' ? open?.shop : 'new'} bill={typeof open === 'object' ? (open ?? undefined) : undefined}
        open={open !== null} close={() => setOpen(null)} />
    </Page>
  )
}

import { useState } from 'react'
import { Navigate, useParams } from 'react-router'
import { BudgetBar } from '@/components/budget-bar'
import { CategoryBars } from '@/components/charts/category-bars'
import { EntryList } from '@/components/entry-list'
import { EventSheet } from '@/components/event-sheet'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { eventDays } from '@/lib/format'
import { activityLink, filterOf } from '@/lib/links'
import { useAccounts, useEvents, useSummary } from '@/lib/queries'

const BACK = '/insights/plan'

/** One trip or project: what it cost so far, on what, and its entries. */
export function EventPage() {
  const id = Number(useParams().id)
  const [editing, setEditing] = useState(false)
  const { data: accounts } = useAccounts()
  const { data: events, error, refetch } = useEvents()
  const event = events?.find((one) => one.id === id)
  const spending = useSummary({ from: '1970-01-01', by: 'category', event: event?.name ?? '', limit: 100 })
  if (error) return <Page title="Event" back={BACK}><Failed error={error} retry={refetch} /></Page>
  if (!events || !accounts) return <Page title="Event" back={BACK}><Loading /></Page>
  if (!event) return <Navigate to={BACK} replace />
  const { currency } = accounts
  return (
    <Page title={event.name} back={BACK} action={<Button variant="outline" onClick={() => setEditing(true)}>Edit</Button>}>
      <div className="grid items-start gap-5 md:grid-cols-2">
        <Section title={eventDays(event) || 'Spent'}>
          <Money amount={event.spent} currency={currency} size="figure" className="px-4" />
          {event.budget && <BudgetBar className="px-4" spent={Number(event.spent)} of={Number(event.budget)} currency={currency} />}
          {spending.data && event.entries > 0 && (
            <CategoryBars rows={spending.data.rows} currency={currency}
              link={(row) => activityLink({ event: event.name, category: filterOf(row) })} />
          )}
        </Section>
        <EntryList filters={{ event: event.name }} empty="Choose this event when you add an expense" />
      </div>
      <EventSheet key={event.name} event={event} currency={currency} open={editing} close={() => setEditing(false)} />
    </Page>
  )
}

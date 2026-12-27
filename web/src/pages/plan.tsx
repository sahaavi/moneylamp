import { Plane, Plus, Target } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { BudgetBar, Left } from '@/components/budget-bar'
import { CategoryIcon } from '@/components/category-icon'
import { EventSheet } from '@/components/event-sheet'
import { InsightTabs } from '@/components/link-tabs'
import { Money } from '@/components/money'
import { MonthSwitcher } from '@/components/month-switcher'
import { Page, Section } from '@/components/page'
import { PlanSheet } from '@/components/plan-sheet'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { call } from '@/lib/api'
import { eventDays, isoDay, monthName, wholeMoney } from '@/lib/format'
import { activityLink, NONE } from '@/lib/links'
import { useAction, useEvents, usePlan } from '@/lib/queries'
import type { BookEvent, Plan, PlanRow } from '@/lib/types'
import { cn } from '@/lib/utils'
import { useMonth } from '@/pages/insights'

const ROW = 'h-auto w-full justify-start gap-3 rounded-lg px-4 py-3 text-left text-base font-normal whitespace-normal'

function Row({ row, currency, onOpen }: { row: PlanRow; currency: string; onOpen: () => void }) {
  return (
    <Button variant="ghost" className={ROW} onClick={onOpen}>
      <CategoryIcon name={row.category} />
      <span className="grid min-w-0 grow gap-1.5">
        <span className="flex justify-between gap-3">
          <span className="truncate font-medium">{row.category}</span>
          <Left amount={row.left} currency={currency} />
        </span>
        <BudgetBar spent={Number(row.spent)} of={Number(row.amount) + Number(row.carried)} currency={currency} />
      </span>
    </Button>
  )
}

function Total({ plan }: { plan: Plan }) {
  const over = plan.left.startsWith('-')
  return (
    <Section title={`${over ? 'Over the plan' : 'Left'} in ${monthName(plan.month)}`}>
      <p className={cn('px-4 text-3xl font-semibold tracking-tight', over && 'text-warning')}>
        {wholeMoney(over ? plan.left.slice(1) : plan.left, plan.currency)}
      </p>
      <BudgetBar className="px-4" spent={Number(plan.spent)} of={Number(plan.planned)} currency={plan.currency} />
    </Section>
  )
}

/** With the rows above, this is everything spent this month. */
function Outside({ plan, onOpen }: { plan: Plan; onOpen: (name: string) => void }) {
  if (!plan.outside.length && !plan.events.length) return null
  return (
    <Section title="Not in the plan">
      <div>
        {plan.outside.map(({ name, spent }) => {
          const none = name === 'No category'
          const content = <><CategoryIcon name={none ? null : name} /><span className="grow truncate">{name}</span><Money amount={spent} currency={plan.currency} whole /></>
          return none ? (
            <Button key={name} asChild variant="ghost" className={ROW}><Link to={activityLink({ month: plan.month, category: NONE })}>{content}</Link></Button>
          ) : (
            <Button key={name} variant="ghost" className={ROW} onClick={() => onOpen(name)}>{content}</Button>
          )
        })}
        {plan.events.map(({ name, spent }) => (
          <div key={name} className="flex items-center gap-3 px-4 py-3">
            <EventIcon /><span className="grow truncate">{name}</span><Money amount={spent} currency={plan.currency} whole />
          </div>
        ))}
      </div>
    </Section>
  )
}

function EventIcon() {
  return <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground"><Plane className="size-4" /></span>
}

function EventRow({ event, currency }: { event: BookEvent; currency: string }) {
  return (
    <Button asChild variant="ghost" className={ROW}>
      <Link to={`/insights/events/${event.id}`}>
        <EventIcon />
        <span className="grid min-w-0 grow gap-1.5">
          <span className="flex justify-between gap-3">
            <span className="truncate font-medium">{event.name}</span>
            {event.left ? <Left amount={event.left} currency={currency} /> : <Money amount={event.spent} currency={currency} whole />}
          </span>
          {event.budget && <BudgetBar spent={Number(event.spent)} of={Number(event.budget)} />}
          <span className="text-sm text-muted-foreground">{eventDays(event)}</span>
        </span>
      </Link>
    </Button>
  )
}

function Events({ currency }: { currency: string }) {
  const [adding, setAdding] = useState(false)
  const [all, setAll] = useState(false)
  const { data: events = [] } = useEvents()
  const shown = events.filter((event) => all || !event.hidden)
  return (
    <Section title="Trips and events" action={<Button variant="ghost" size="sm" className="-mr-3" onClick={() => setAdding(true)}><Plus />Event</Button>}>
      {shown.length > 0 && <div>{shown.map((event) => <EventRow key={event.id} event={event} currency={currency} />)}</div>}
      {events.length === 0 && <p className="px-4 text-sm text-muted-foreground">A budget of its own for a trip, a move or a wedding.</p>}
      {shown.length < events.length && <Button variant="ghost" className="mx-4" onClick={() => setAll(true)}>Show hidden</Button>}
      <EventSheet currency={currency} open={adding} close={() => setAdding(false)} />
    </Section>
  )
}

function NoPlan({ onAdd }: { onAdd: () => void }) {
  const start = useAction(() => call('POST', 'plan/start'))
  return (
    <Section>
      <Empty icon={Target} title="Decide what a month may cost">
        <Button disabled={start.isPending} onClick={() => start.mutate()}>Start from what I usually spend</Button>
        <Button variant="ghost" onClick={onAdd}>Start empty</Button>
      </Empty>
    </Section>
  )
}

/** "How much is left?" */
export function PlanPage() {
  const [month, setMonth] = useMonth()
  const [open, setOpen] = useState<string | null>(null)
  const { data: plan, error, refetch } = usePlan(month)
  return (
    <Page title="Insights" action={<MonthSwitcher month={month} onChange={setMonth} />}>
      <InsightTabs month={month} />
      {error && <Failed error={error} retry={refetch} />}
      {!plan && !error && <Loading />}
      {plan && (
        <div className="grid items-start gap-5 md:grid-cols-[3fr_2fr]">
          <div className="grid gap-5">
            {plan.rows.length > 0 ? (
              <Section title="Plan" action={<Button variant="ghost" size="sm" className="-mr-3" onClick={() => setOpen('')}><Plus />Category</Button>}>
                <div>{plan.rows.map((row) => <Row key={row.category} row={row} currency={plan.currency} onOpen={() => setOpen(row.category)} />)}</div>
              </Section>
            ) : month < isoDay().slice(0, 7) ? (
              <Section><Empty icon={Target} title={`No plan in ${monthName(month)}`} /></Section>
            ) : <NoPlan onAdd={() => setOpen('')} />}
          </div>
          <div className="grid gap-5 max-md:contents">
            {plan.rows.length > 0 && <div className="max-md:-order-1"><Total plan={plan} /></div>}
            {plan.rows.length > 0 && <Outside plan={plan} onOpen={setOpen} />}
            <Events currency={plan.currency} />
          </div>
          <PlanSheet plan={plan} name={open} close={() => setOpen(null)} />
        </div>
      )}
    </Page>
  )
}

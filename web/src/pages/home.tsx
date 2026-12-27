import { ArrowDownRight, ArrowUpRight, Bot, ChevronRight, Sparkles } from 'lucide-react'
import { Link } from 'react-router'
import { BudgetBar, Left } from '@/components/budget-bar'
import { CategoryBars } from '@/components/charts/category-bars'
import { HaveOweBar } from '@/components/charts/two-part-bar'
import { SpendingLine, ValueLine } from '@/components/charts'
import { EntryRow } from '@/components/entry-row'
import { Invitation } from '@/components/invitation'
import { ListRow, ROW } from '@/components/list-row'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { addMonths, isoDay, monthName, shortMonth, wholeMoney } from '@/lib/format'
import { activityLink, filterOf } from '@/lib/links'
import { useAccounts, useChecks, useEntries, useGroups, usePlan, useSummary, useWorth } from '@/lib/queries'
import { compareDays } from '@/lib/running-total'
import { myPayments, otherOf, owesTitle } from '@/lib/shared'
import type { Summary } from '@/lib/types'

function Difference({ summary }: { summary: Summary }) {
  const before = Number(summary.before?.spent ?? 0)
  if (!before) return null
  const more = Number(summary.spent) - before
  const Icon = more > 0 ? ArrowUpRight : ArrowDownRight
  return (
    <p className="-mt-2 flex items-center gap-1 px-4 text-sm text-muted-foreground">
      <Icon aria-hidden className="size-4" />
      {wholeMoney(Math.abs(more), summary.currency)} {more > 0 ? 'more' : 'less'} than last month by now
    </p>
  )
}

function PlanLeft({ month }: { month: string }) {
  const { data: plan } = usePlan(month)
  if (!plan?.rows.length) return null
  return (
    <Link to="/insights/plan" className="mx-2 grid gap-2 rounded-lg px-2 py-1 text-sm outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring">
      <BudgetBar spent={Number(plan.spent)} of={Number(plan.planned)} />
      <span className="flex justify-between"><span>Plan</span><Left amount={plan.left} currency={plan.currency} /></span>
    </Link>
  )
}

function Spent({ month }: { month: string }) {
  const earlier = addMonths(month, -1)
  const summary = useSummary({ period: month, by: 'category', compare: 'true' })
  const now = useSummary({ period: month, by: 'day', limit: 31 })
  const before = useSummary({ period: earlier, by: 'day', limit: 31 })
  const failed = [summary, now, before].find(({ error }) => error)
  if (failed?.error) return <Failed error={failed.error} retry={failed.refetch} />
  if (!summary.data || !now.data || !before.data) return <Loading rows={1} />
  const today = Number(now.data.to.slice(8))
  const days = compareDays(month, today, now.data.rows, earlier, before.data.rows)
  const { spent, currency } = summary.data
  return (
    <Section title={`Spent in ${monthName(month)}`}>
      <Money amount={spent} currency={currency} whole size="figure" className="px-4" />
      <Difference summary={summary.data} />
      <PlanLeft month={month} />
      <SpendingLine days={days} currency={currency} names={{ now: shortMonth(month), before: shortMonth(earlier) }} />
    </Section>
  )
}

function NetWorth() {
  const accounts = useAccounts()
  const worth = useWorth(6)
  const failed = [accounts, worth].find(({ error }) => error)
  if (failed?.error) return <Failed error={failed.error} retry={failed.refetch} />
  if (!accounts.data || !worth.data) return <Loading rows={1} />
  const { totals, currency } = accounts.data
  return (
    <Section title="Net worth" action={<More to="/accounts" />}>
      <Money amount={totals.net} currency={currency} whole size="figure" className="px-4" />
      <ValueLine name="Net worth" currency={currency} points={worth.data.rows.map(({ date, net }) => ({ date, value: net }))} />
      <HaveOweBar own={totals.own} owe={totals.owe} currency={currency} />
    </Section>
  )
}

function More({ to }: { to: string }) {
  return <Button asChild variant="ghost" size="sm" className="-mr-3"><Link to={to}>See all</Link></Button>
}

function ToCheck() {
  const { data: checks = [] } = useChecks()
  if (!checks.length) return null
  return (
    <Link
      to="/activity/check"
      className="flex items-center gap-3 rounded-xl bg-warning-soft px-4 py-3 font-medium text-warning outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <Sparkles aria-hidden className="size-5" />
      <span className="grow">{checks.length} to check</span>
      <ChevronRight aria-hidden className="size-5" />
    </Link>
  )
}

/** One line per person, only for those who split costs. */
function OpenShares() {
  const { data: groups = [] } = useGroups()
  const open = groups.flatMap((group) => myPayments(group).map((payment) => ({ group, payment })))
  if (!open.length) return null
  return (
    <Section>
      <div>
        {open.map(({ group, payment }) => (
          <Link key={`${group.id} ${otherOf(payment)}`} to={`/shared/${group.id}`} className={ROW}>
            <ListRow initial={otherOf(payment)} name={owesTitle(payment)} detail={group.name}>
              <Money amount={payment.amount} currency={group.currency} />
            </ListRow>
          </Link>
        ))}
      </div>
    </Section>
  )
}

function FirstEntry() {
  return (
    <Section>
      <Empty icon={Bot} title="Tell your agent what you spent">
        <p className="text-sm text-muted-foreground">“Log this statement” or “lunch 18.75 on my Visa”</p>
        <Button asChild variant="outline"><Link to="/settings/agents#connect">Connect an agent</Link></Button>
      </Empty>
    </Section>
  )
}

/** "Am I OK this month?" */
export function Home() {
  const month = isoDay().slice(0, 7)
  const summary = useSummary({ period: month, by: 'category', compare: 'true' })
  const latest = useEntries({ limit: 20 })
  const shown = latest.data?.entries.filter((entry) => entry.kind !== 'opening').slice(0, 5) ?? []
  const spending = summary.data?.rows.slice(0, 5) ?? []
  const currency = summary.data?.currency
  const started = shown.length > 0
  return (
    <Page title="Home">
      <Invitation />
      <ToCheck />
      <div className="grid items-start gap-5 md:grid-cols-[3fr_2fr]">
        <div className="grid gap-5">
          {latest.data && !started && <FirstEntry />}
          {started && <Spent month={month} />}
          {currency && started && spending.length > 0 && (
            <Section title="Where it went" action={<More to="/insights" />}>
              <CategoryBars
                rows={spending} currency={currency}
                link={(row) => activityLink({ month, category: filterOf(row) })}
              />
            </Section>
          )}
        </div>
        <div className="grid gap-5">
          <NetWorth />
          <OpenShares />
          {currency && started && (
            <Section title="Latest" action={<More to="/activity" />}>
              <div>{shown.map((entry) => <EntryRow key={entry.id} entry={entry} />)}</div>
            </Section>
          )}
        </div>
      </div>
      {latest.error && <Failed error={latest.error} retry={latest.refetch} />}
    </Page>
  )
}

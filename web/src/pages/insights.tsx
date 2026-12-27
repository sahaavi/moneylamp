import { ChartColumn } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { CategoryBars } from '@/components/charts/category-bars'
import { InOutBars } from '@/components/charts'
import { InsightTabs } from '@/components/link-tabs'
import { MonthSwitcher } from '@/components/month-switcher'
import { Page, Section } from '@/components/page'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { WorthALook } from '@/components/worth-a-look'
import { addMonths, daysIn, isoDay } from '@/lib/format'
import { activityLink, filterOf } from '@/lib/links'
import { useSummary } from '@/lib/queries'
import type { SummaryRow } from '@/lib/types'

const MONTHS = 6
const FIRST = 8

function InAndOut({ month }: { month: string }) {
  const first = addMonths(month, 1 - MONTHS)
  const range = { from: `${first}-01`, to: `${month}-${daysIn(month)}`, by: 'month' } as const
  const spent = useSummary(range)
  const income = useSummary({ ...range, of: 'income' })
  const failed = [spent, income].find(({ error }) => error)
  if (failed?.error) return <Failed error={failed.error} retry={failed.refetch} />
  if (!spent.data || !income.data) return <Loading rows={1} />
  const of = (rows: SummaryRow[], name: string) => Number(rows.find((row) => row.name === name)?.amount ?? 0)
  const months = Array.from({ length: MONTHS }, (_, index) => addMonths(first, index))
    .map((name) => ({ month: name, income: of(income.data.rows, name), spent: of(spent.data.rows, name) }))
  return <Section title="In and spent"><InOutBars months={months} currency={spent.data.currency} /></Section>
}

function Where({ month }: { month: string }) {
  const [by, setBy] = useState<'category' | 'merchant'>('category')
  const [all, setAll] = useState(false)
  const { data, error, refetch } = useSummary({ period: month, by, compare: 'true', limit: 100 })
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  const rows = all ? data.rows : data.rows.slice(0, FIRST)
  const link = (row: SummaryRow) => activityLink({ month, [by === 'category' ? 'category' : 'shop']: filterOf(row) })
  const other = by === 'category' ? 'merchant' : 'category'
  return (
    <Section title="Where it went" action={(
      <Button variant="ghost" size="sm" className="-mr-3" onClick={() => setBy(other)}>By {other === 'merchant' ? 'shop' : 'category'}</Button>
    )}>
      {rows.length ? <CategoryBars rows={rows} currency={data.currency} link={link} plain={by === 'merchant'} finished={month !== isoDay().slice(0, 7)} /> : <Empty icon={ChartColumn} title="Nothing spent" />}
      {rows.length < data.rows.length && <Button variant="ghost" className="mx-4" onClick={() => setAll(true)}>Show all</Button>}
    </Section>
  )
}

/** The month sits in the address, so the tabs and "back" keep it. */
export function useMonth() {
  const [params, setParams] = useSearchParams()
  const month = params.get('month') ?? isoDay().slice(0, 7)
  return [month, (next: string) => setParams({ month: next }, { replace: true })] as const
}

/** "Where does it go?" */
export function Insights() {
  const [month, setMonth] = useMonth()
  return (
    <Page title="Insights" action={<MonthSwitcher month={month} onChange={setMonth} />}>
      <InsightTabs month={month} />
      <WorthALook month={month} />
      <div className="grid items-start gap-5 md:grid-cols-[3fr_2fr]">
        <Where month={month} />
        <InAndOut month={month} />
      </div>
    </Page>
  )
}

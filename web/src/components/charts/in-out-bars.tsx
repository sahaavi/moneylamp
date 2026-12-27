import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import { ChartTip } from '@/components/charts/chart-tip'
import { monthName, shortMonth, wholeMoney } from '@/lib/format'

export type InOut = { month: string; income: number; spent: number }

const PARTS = [
  { key: 'income', name: 'In', fill: 'var(--chart)', dot: 'bg-chart' },
  { key: 'spent', name: 'Spent', fill: 'var(--chart-second)', dot: 'bg-chart-second' },
] as const

/** Money in next to money spent, month by month. The names carry this month's figures. */
export function InOutBars({ months, currency }: { months: InOut[]; currency: string }) {
  const now = months.at(-1)
  if (!now) return null
  return (
    <>
      <div className="h-40 px-4">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={months} barGap={2} barCategoryGap="30%" margin={{ top: 6, right: 0, bottom: 0, left: 0 }}>
            <XAxis dataKey="month" tickFormatter={shortMonth} tickLine={false} axisLine={false}
              tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }} />
            <Tooltip
              cursor={{ fill: 'var(--muted)' }}
              content={({ active, payload }) => {
                const point = payload?.[0]?.payload as InOut | undefined
                return active && point && (
                  <ChartTip title={monthName(point.month)} currency={currency}
                    lines={PARTS.map(({ key, name, fill }) => ({ name, value: point[key], color: fill }))} />
                )
              }}
            />
            {PARTS.map(({ key, fill }) => (
              <Bar key={key} dataKey={key} fill={fill} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="flex justify-between px-4 text-sm">
        {PARTS.map(({ key, name, dot }) => (
          <span key={key} className="flex items-center gap-1.5">
            <span aria-hidden className={`size-2 rounded-full ${dot}`} />{name} {wholeMoney(now[key], currency)}
          </span>
        ))}
      </div>
    </>
  )
}

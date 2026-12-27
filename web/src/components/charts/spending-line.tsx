import { Area, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartTip } from '@/components/charts/chart-tip'
import type { RunningDay } from '@/lib/running-total'

/** This month as a solid line, the month before as a quiet dashed one. */
export function SpendingLine({ days, names, currency }: {
  days: RunningDay[]
  names: { now: string; before: string }
  currency: string
}) {
  const hasBefore = days.some(({ before }) => before !== null)
  return (
    <figure className="grid gap-2 px-4">
      <div className="h-40">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={days} margin={{ top: 6, right: 6, bottom: 0, left: 6 }}>
            <XAxis dataKey="day" ticks={[1, 10, 20, days.length]} tickLine={false} axisLine={false}
              tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }} />
            <YAxis hide domain={[(low: number) => Math.min(0, low), 'dataMax']} />
            <Tooltip
              cursor={{ stroke: 'var(--border)' }}
              content={({ active, payload }) => {
                const day = payload?.[0]?.payload as RunningDay | undefined
                return active && day && (
                  <ChartTip title={`By day ${day.day}`} currency={currency} lines={[
                    { name: names.now, value: day.now, color: 'var(--chart)' },
                    { name: names.before, value: day.before, color: 'var(--muted-foreground)' },
                  ]} />
                )
              }}
            />
            <Line dataKey="before" stroke="var(--muted-foreground)" strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
            <Area dataKey="now" stroke="var(--chart)" strokeWidth={2.5} fill="var(--accent)" dot={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {hasBefore && (
        <figcaption className="flex gap-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-chart" />{names.now}</span>
          <span className="flex items-center gap-1.5"><span className="w-4 border-t border-dashed border-muted-foreground" />{names.before}</span>
        </figcaption>
      )}
    </figure>
  )
}

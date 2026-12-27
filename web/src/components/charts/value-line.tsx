import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartTip } from '@/components/charts/chart-tip'
import { shortDate, shortMonth } from '@/lib/format'

/** One value over time: net worth, or the balance of an account. An investment also shows what was put in. */
export function ValueLine({ name, points, currency, tall, daily }: {
  name: string
  points: { date: string; value: string; putIn?: string }[]
  currency: string
  tall?: boolean
  /** One point a day. A balance holds until the next change, so the line has steps. */
  daily?: boolean
}) {
  if (points.length < 2) return null
  const data = points.map(({ date, value, putIn }) => ({ date, value: Number(value), putIn: putIn === undefined ? undefined : Number(putIn) }))
  const type = daily ? 'stepAfter' : 'linear'
  return (
    <div className={tall ? 'h-48 px-4' : 'h-24 px-4'}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 12, bottom: 0, left: 12 }}>
          <XAxis dataKey="date" tickFormatter={daily ? shortDate : shortMonth} tickLine={false} axisLine={false} minTickGap={daily ? 48 : 16}
            tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }} />
          <YAxis hide domain={['auto', 'auto']} />
          <Tooltip
            cursor={{ stroke: 'var(--border)' }}
            content={({ active, payload }) => {
              const point = payload?.[0]?.payload as (typeof data)[number] | undefined
              return active && point && (
                <ChartTip title={shortDate(point.date)} currency={currency} lines={[
                  { name, value: point.value, color: 'var(--chart)' }, { name: 'You put in', value: point.putIn, color: 'var(--chart-second)' },
                ]} />
              )
            }}
          />
          {data[0]?.putIn !== undefined && <Line dataKey="putIn" type={type} stroke="var(--chart-second)" strokeWidth={2} dot={false} isAnimationActive={false} />}
          <Line dataKey="value" type={type} stroke="var(--chart)" strokeWidth={2.5} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

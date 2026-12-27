import { wholeMoney } from '@/lib/format'
import { cn } from '@/lib/utils'

type Part = { name: string; amount: string; color: 'bg-chart' | 'bg-chart-second' | 'bg-warning' }

/** Two amounts in one bar, with their names below it. */
export function TwoPartBar({ parts, currency }: { parts: [Part, Part]; currency: string }) {
  const [first, second] = parts.map(({ amount }) => Math.abs(Number(amount))) as [number, number]
  if (!first && !second) return null
  return (
    <div className="grid gap-2 px-4 text-sm">
      <div aria-hidden className="flex h-2 gap-0.5 overflow-hidden rounded-full">
        <span className={parts[0].color} style={{ width: `${(first / (first + second)) * 100}%` }} />
        <span className={cn('grow', parts[1].color)} />
      </div>
      <div className="flex justify-between">
        {parts.map(({ name, amount, color }) => (
          <span key={name} className="flex items-center gap-1.5">
            <span aria-hidden className={cn('size-2 rounded-full', color)} />{name} {wholeMoney(amount, currency)}
          </span>
        ))}
      </div>
    </div>
  )
}

/** What you have against what you owe. */
export function HaveOweBar({ own, owe, currency }: { own: string; owe: string; currency: string }) {
  return <TwoPartBar currency={currency} parts={[{ name: 'Have', amount: own, color: 'bg-chart' }, { name: 'Owe', amount: owe, color: 'bg-chart-second' }]} />
}

/** The money that was moved into an investment, and what it became on top of that. */
export function GrowthBar({ putIn, value, currency }: { putIn: string; value: string; currency: string }) {
  const growth = Number(value) - Number(putIn)
  return (
    <TwoPartBar currency={currency} parts={[
      { name: 'You put in', amount: putIn, color: 'bg-chart-second' },
      { name: growth < 0 ? 'Lost' : 'Growth', amount: String(Math.abs(growth)), color: growth < 0 ? 'bg-warning' : 'bg-chart' },
    ]} />
  )
}

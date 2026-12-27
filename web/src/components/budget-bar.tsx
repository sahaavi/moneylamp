import { Money } from '@/components/money'
import { cn } from '@/lib/utils'

const percent = (part: number, whole: number) => `${whole > 0 ? Math.min(Math.max(part / whole, 0), 1) * 100 : 0}%`

/** How much of an amount is used. What went over it has its own colour. */
export function BudgetBar({ spent, of, currency, className }: { spent: number; of: number; currency?: string; className?: string }) {
  const plan = Math.max(of, 0)
  const over = spent > plan
  return (
    <span className={cn('grid gap-1.5', className)}>
      <span className="flex h-2 gap-0.5 overflow-hidden rounded-full bg-muted">
        <span className="rounded-full bg-chart" style={{ width: over ? percent(plan, spent) : percent(spent, plan) }} />
        {over && <span className="grow rounded-full bg-warning" />}
      </span>
      {currency && (
        <span className="text-sm text-muted-foreground">
          <Money amount={String(spent)} currency={currency} whole /> of <Money amount={String(of)} currency={currency} whole />
        </span>
      )}
    </span>
  )
}

/** "60 left" or "35 over". */
export function Left({ amount, currency }: { amount: string; currency: string }) {
  const over = amount.startsWith('-')
  return (
    <span className={cn('whitespace-nowrap', over && 'text-warning')}>
      <Money amount={over ? amount.slice(1) : amount} currency={currency} whole /> {over ? 'over' : 'left'}
    </span>
  )
}

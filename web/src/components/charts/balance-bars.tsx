import { Money } from '@/components/money'
import { PersonBadge } from '@/components/person-badge'
import type { Group } from '@/lib/types'
import { cn } from '@/lib/utils'

/** One bar per person around zero: to the left owes, to the right gets back. */
export function BalanceBars({ people, currency }: Pick<Group, 'people' | 'currency'>) {
  const largest = Math.max(...people.map(({ balance }) => Math.abs(Number(balance))), 1)
  return (
    <ul className="grid gap-3 px-4">
      {people.map(({ id, name, me, balance }) => {
        const amount = Number(balance)
        const width = `${(Math.abs(amount) / largest) * 50}%`
        return (
          <li key={id} className="flex items-center gap-3">
            <PersonBadge name={name} />
            <span className="grid min-w-0 grow gap-1.5">
              <span className="flex justify-between gap-3">
                <span className="truncate">{me ? 'You' : name}</span>
                <span className="text-sm whitespace-nowrap text-muted-foreground">
                  {amount === 0 ? 'even' : (
                    <>{amount > 0 ? (me ? 'get back ' : 'gets back ') : (me ? 'owe ' : 'owes ')}<Money className="text-foreground" amount={balance.replace('-', '')} currency={currency} /></>
                  )}
                </span>
              </span>
              <span className="relative h-2 rounded-full bg-muted">
                <span style={{ width }} className={cn('absolute inset-y-0', amount < 0 ? 'right-1/2 rounded-l-full bg-warning' : 'left-1/2 rounded-r-full bg-chart')} />
                <span className="absolute -inset-y-0.5 left-1/2 w-0.5 bg-foreground" />
              </span>
            </span>
          </li>
        )
      })}
    </ul>
  )
}

import { money, wholeMoney } from '@/lib/format'
import { useHome } from '@/lib/queries'
import { cn } from '@/lib/utils'

type Props = {
  amount: string
  currency: string
  /** "in" is money coming in: green with a plus. Everything else is plain. */
  way?: 'in' | 'plain'
  size?: 'row' | 'figure'
  /** Without cents, where the exact amount is one click away. */
  whole?: boolean
  className?: string
}

export function Money({ amount, currency, way = 'plain', size = 'row', whole, className }: Props) {
  const home = useHome()
  return (
    <span
      className={cn(
        'whitespace-nowrap',
        size === 'figure' ? 'text-3xl font-semibold tracking-tight' : 'font-medium',
        way === 'in' && 'text-good',
        className,
      )}
    >
      {way === 'in' && '+'}
      {whole ? wholeMoney(amount, currency) : money(amount, currency, home)}
    </span>
  )
}

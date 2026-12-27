import type { ComponentProps } from 'react'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

/** The app reads "1,450.00" and "1.450,00" alike, so the text goes there as typed. */
export function MoneyInput({ currency, className, ...props }: ComponentProps<'input'> & { currency: string }) {
  return (
    <div className="relative">
      <Input inputMode="decimal" autoComplete="off" placeholder="0" {...props} className={cn('pr-14 text-right', className)} />
      <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">
        {currency}
      </span>
    </div>
  )
}

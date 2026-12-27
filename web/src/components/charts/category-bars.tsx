import { Link } from 'react-router'
import { CategoryIcon } from '@/components/category-icon'
import { Money } from '@/components/money'
import type { SummaryRow } from '@/lib/types'

/** Largest first. The thin mark shows the month before, up to the same day while this one is running. */
export function CategoryBars({ rows, currency, link, plain, finished }: {
  rows: SummaryRow[]
  currency: string
  link: (row: SummaryRow) => string
  /** Shops have no icon. */
  plain?: boolean
  finished?: boolean
}) {
  const largest = Math.max(...rows.flatMap((row) => [Number(row.amount), Number(row.before ?? 0)]), 1)
  const width = (amount: string) => `${Math.max(0, (Number(amount) / largest) * 100)}%`
  const compared = rows.some((row) => Number(row.before ?? 0) > 0)
  return (
    <>
    <ul className="grid gap-1 px-2">
      {rows.map((row) => (
        <li key={row.name}>
          <Link to={link(row)} className="flex items-center gap-3 rounded-lg px-2 py-2 outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring">
            {!plain && <CategoryIcon name={row.group === '' ? null : row.name} />}
            <span className="grid min-w-0 grow gap-1.5">
              <span className="flex justify-between gap-3">
                <span className="truncate">{row.name}</span>
                <Money amount={row.amount} currency={currency} />
              </span>
              <span className="relative h-1.5 rounded-full bg-muted">
                <span className="absolute inset-y-0 left-0 rounded-full bg-chart" style={{ width: width(row.amount) }} />
                {Number(row.before ?? 0) > 0 && (
                  <span className="absolute -inset-y-0.5 w-0.5 bg-foreground" style={{ left: width(row.before ?? '0') }} />
                )}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
    {compared && (
      <p className="flex items-center gap-1.5 px-4 text-xs text-muted-foreground">
        <span aria-hidden className="h-2.5 w-0.5 bg-foreground" />{finished ? 'Month before' : 'Last month by now'}
      </p>
    )}
    </>
  )
}

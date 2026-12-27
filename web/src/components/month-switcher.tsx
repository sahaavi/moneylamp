import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { addMonths, isoDay, monthName } from '@/lib/format'

export function MonthSwitcher({ month, onChange }: {
  month: string
  onChange: (month: string) => void
}) {
  const now = isoDay().slice(0, 7)
  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="icon" aria-label="Month before" onClick={() => onChange(addMonths(month, -1))}>
        <ChevronLeft />
      </Button>
      <span aria-live="polite" className="min-w-28 text-center font-medium">{monthName(month)}</span>
      <Button
        variant="ghost" size="icon" aria-label="Month after" disabled={month >= now}
        onClick={() => onChange(addMonths(month, 1))}
      >
        <ChevronRight />
      </Button>
    </div>
  )
}

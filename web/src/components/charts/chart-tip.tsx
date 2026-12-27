import { wholeMoney } from '@/lib/format'

type Line = { name: string; value: number | null | undefined; color: string }

/** The small box next to the pointer, the same in every chart. */
export function ChartTip({ title, lines, currency }: { title: string; lines: Line[]; currency: string }) {
  return (
    <div className="grid gap-1 rounded-lg border bg-popover px-3 py-2 text-xs shadow-sm">
      <span className="text-muted-foreground">{title}</span>
      {lines.map(({ name, value, color }) => typeof value === 'number' && (
        <span key={name} className="flex items-center gap-2">
          <span className="size-2 rounded-full" style={{ background: color }} />
          <span className="grow">{name}</span>
          <span className="font-medium">{wholeMoney(value, currency)}</span>
        </span>
      ))}
    </div>
  )
}

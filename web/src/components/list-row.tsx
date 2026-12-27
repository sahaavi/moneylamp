import { ChevronRight, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { PersonBadge } from '@/components/person-badge'

/** One line of a settings list: an icon, a name, what it is now, and something to press. */
export function ListRow({ icon: Icon, badge, initial, name, detail, go, children }: {
  icon?: LucideIcon
  /** Something else in the place of the icon. */
  badge?: ReactNode
  /** A person instead of an icon. */
  initial?: string
  name: string
  detail?: string
  /** The whole row leads somewhere. */
  go?: boolean
  children?: ReactNode
}) {
  return (
    <span className="flex w-full items-center gap-3 px-4 py-3 text-left">
      {Icon && (
        <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground">
          <Icon className="size-4" />
        </span>
      )}
      {badge}
      {initial && <PersonBadge name={initial} />}
      <span className="min-w-0 grow">
        <span className="block truncate font-medium">{name}</span>
        {detail && <span className="block truncate text-sm text-muted-foreground">{detail}</span>}
      </span>
      {children}
      {go && <ChevronRight aria-hidden className="size-5 shrink-0 text-muted-foreground" />}
    </span>
  )
}

/** For a link or a button around a row. */
export const ROW = 'block h-auto w-full rounded-lg p-0 text-base font-normal outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring'

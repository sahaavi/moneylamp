import { CircleAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

export function Empty({ icon: Icon, title, children }: {
  icon: LucideIcon
  title: string
  children?: ReactNode
}) {
  return (
    <div className="grid justify-items-center gap-3 px-6 py-12 text-center">
      <span className="grid size-12 place-items-center rounded-full bg-accent text-accent-foreground">
        <Icon aria-hidden className="size-5" />
      </span>
      <p className="font-medium">{title}</p>
      {children}
    </div>
  )
}

export function Failed({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div role="alert" className="flex items-center gap-3 rounded-xl border bg-card p-4 text-sm">
      <CircleAlert aria-hidden className="size-5 shrink-0 text-destructive" />
      <p className="grow">{error.message}</p>
      {retry && <Button variant="outline" size="sm" onClick={retry}>Try again</Button>}
    </div>
  )
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="grid gap-3">
      {Array.from({ length: rows }, (_, index) => <Skeleton key={index} className="h-14 rounded-xl" />)}
    </div>
  )
}

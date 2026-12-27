import { ChevronLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { cn } from '@/lib/utils'

/** Every page: one title, at most one action, then cards. A page inside another has a way back. */
export function Page({ title, back, action, narrow, children }: {
  title: string
  back?: string
  action?: ReactNode
  narrow?: boolean
  children: ReactNode
}) {
  return (
    <main className={cn('mx-auto grid w-full grid-cols-1 content-start gap-5 px-4 pt-5 pb-28 md:px-8 md:pt-8 md:pb-12', narrow ? 'max-w-2xl' : 'max-w-5xl')}>
      <title>{`${title} · Moneylamp`}</title>
      <header className="flex min-h-9 flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-1">
          {back && (
            <Button asChild variant="ghost" size="icon" className="-ml-2 shrink-0" aria-label="Back">
              <Link to={back}><ChevronLeft /></Link>
            </Button>
          )}
          <h1 className="truncate text-xl font-semibold">{title}</h1>
        </div>
        {action}
      </header>
      {children}
    </main>
  )
}

export function Section({ title, action, children, className }: {
  title?: string
  action?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <Card className={cn('gap-3 rounded-xl py-4 shadow-none', className)}>
      {(title || action) && (
        <div className="-my-1 flex min-h-8 items-center justify-between gap-3 px-4">
          <h2 className="font-medium">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </Card>
  )
}

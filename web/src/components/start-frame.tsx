import type { ReactNode } from 'react'
import { Logo } from '@/components/logo'
import { Card } from '@/components/ui/card'
import { cn } from '@/lib/utils'

/** The frame around everything before Home: sign-in and the three set-up steps. */
export function StartFrame({ title, step, children }: { title: string; step?: number; children: ReactNode }) {
  return (
    <main className="mx-auto grid min-h-dvh w-full max-w-md content-center gap-6 px-4 py-8">
      <title>{`${title} · Moneylamp`}</title>
      <div className="flex items-center justify-between">
        <Logo />
        {step && (
          <div role="img" aria-label={`Step ${step} of 3`} className="flex gap-1.5">
            {[1, 2, 3].map((dot) => (
              <span key={dot} className={cn('h-1.5 w-6 rounded-full', dot <= step ? 'bg-primary' : 'bg-chart-soft')} />
            ))}
          </div>
        )}
      </div>
      <Card className="gap-5 rounded-xl p-6 shadow-none">
        <h1 className="text-xl font-semibold">{title}</h1>
        {children}
      </Card>
    </main>
  )
}

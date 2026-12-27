import { type ComponentType, createElement, lazy, type ReactNode, Suspense } from 'react'

/** The chart library is large. A page shows at once, and keeps the space for a chart that is still on its way. */
function later<Props extends object>(load: () => Promise<{ default: (props: Props) => ReactNode }>, height: string) {
  const Loaded = lazy(load) as ComponentType<Props>
  return (props: Props) => <Suspense fallback={<div className={height} />}>{createElement(Loaded, props)}</Suspense>
}

export const SpendingLine = later(async () => ({ default: (await import('./spending-line')).SpendingLine }), 'h-46')
export const InOutBars = later(async () => ({ default: (await import('./in-out-bars')).InOutBars }), 'h-46')
export const ValueLine = later(async () => ({ default: (await import('./value-line')).ValueLine }), 'h-24')

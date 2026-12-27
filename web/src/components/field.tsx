import { type ReactNode, useId } from 'react'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api'

type Parts = { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }

/** A label, a control and, when the app refuses the value, the reason right below it. */
export function Field({ label, name, error, hint, children }: {
  label: string
  name?: string
  error?: Error | null
  hint?: string
  children: (parts: Parts) => ReactNode
}) {
  const id = useId()
  const wrong = error instanceof ApiError && name && error.field === name ? error.message : ''
  const text = wrong || hint
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children({
        id,
        'aria-invalid': wrong ? true : undefined,
        'aria-describedby': text ? `${id}-text` : undefined,
      })}
      {text && (
        <p id={`${id}-text`} className={wrong ? 'text-sm text-destructive' : 'text-sm text-muted-foreground'}>
          {text}
        </p>
      )}
    </div>
  )
}

/** For errors that belong to no single field. */
export function FormError({ error, fields }: { error?: Error | null; fields: string[] }) {
  if (!error || (error instanceof ApiError && fields.includes(error.field))) return null
  return <p role="alert" className="text-sm text-destructive">{error.message}</p>
}

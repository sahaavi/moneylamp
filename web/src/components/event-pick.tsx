import { Field } from '@/components/field'
import { asChoices, Pick } from '@/components/pick'
import { NONE } from '@/lib/links'

/** The trip or project an entry belongs to. */
export function EventPick({ value, names, error, onPick }: {
  value: string
  names: string[]
  error: Error | null
  onPick: (name: string) => void
}) {
  return (
    <Field label="Event" name="event" error={error}>
      {(parts) => (
        <Pick {...parts} value={value || NONE} onPick={(name) => onPick(name === NONE ? '' : name)}
          choices={[{ value: NONE, name: 'None' }, ...asChoices(names)]} />
      )}
    </Field>
  )
}

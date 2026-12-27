import type { ComponentProps } from 'react'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

type Choice = { value: string; name: string }

/** The one drop-down of the app. */
export function Pick({ value, onPick, choices, placeholder, ...parts }: {
  value: string
  onPick: (value: string) => void
  choices: Choice[]
  placeholder?: string
} & Omit<ComponentProps<typeof SelectTrigger>, 'value' | 'children'>) {
  return (
    <Select value={value} onValueChange={onPick}>
      <SelectTrigger className="w-full" {...parts}><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent>
        {choices.map((choice) => <SelectItem key={choice.value} value={choice.value}>{choice.name}</SelectItem>)}
      </SelectContent>
    </Select>
  )
}

export const asChoices = (names: string[]): Choice[] => names.map((name) => ({ value: name, name }))

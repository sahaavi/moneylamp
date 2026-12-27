import {
  ArrowLeftRight, Baby, Bus, Car, CircleDollarSign, CircleHelp, Clapperboard, Dog, Gift, HeartPulse,
  House, Landmark, Lightbulb, type LucideIcon, Percent, Plane, Repeat, Scale, ShieldCheck, Shirt,
  ShoppingBasket, Smartphone, Sofa, Tag, Utensils, Wallet,
} from 'lucide-react'
import { cn } from '@/lib/utils'

/** The first word that fits decides. People can name categories as they like. */
const ICONS: [RegExp, LucideIcon][] = [
  [/rent|mortgage|housing/, House],
  [/utilit|hydro|electric|water|heating/, Lightbulb],
  [/phone|internet|mobile/, Smartphone],
  [/home|furnit/, Sofa],
  [/grocer|supermarket/, ShoppingBasket],
  [/eating|restaurant|coffee|food/, Utensils],
  [/transport|transit|bus|train/, Bus],
  [/\bcar\b|gas|fuel|parking/, Car],
  [/health|doctor|pharmac|dent/, HeartPulse],
  [/cloth|shoes|shopping/, Shirt],
  [/fun|movie|hobb|entertain/, Clapperboard],
  [/subscription|stream/, Repeat],
  [/travel|trip|hotel|holiday|vacation/, Plane],
  [/gift|donation|charit/, Gift],
  [/insurance/, ShieldCheck],
  [/fee/, Landmark],
  [/tax/, Scale],
  [/salary|wage|pay/, Wallet],
  [/interest|dividend/, Percent],
  [/kid|child|baby|school/, Baby],
  [/pet|dog|cat\b/, Dog],
  [/income/, CircleDollarSign],
]

export function categoryIcon(name: string) {
  const word = name.toLowerCase()
  return ICONS.find(([pattern]) => pattern.test(word))?.[1] ?? Tag
}

export function CategoryIcon({ name, transfer, className }: {
  name?: string | null
  transfer?: boolean
  className?: string
}) {
  const Icon = transfer ? ArrowLeftRight : name ? categoryIcon(name) : CircleHelp
  return (
    <span
      aria-hidden
      className={cn(
        'grid size-9 shrink-0 place-items-center rounded-full',
        name || transfer ? 'bg-accent text-accent-foreground' : 'bg-warning-soft text-warning',
        className,
      )}
    >
      <Icon className="size-4" />
    </span>
  )
}

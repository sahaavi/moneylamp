import { TrendingUp } from 'lucide-react'
import { Link } from 'react-router'
import { CategoryIcon } from '@/components/category-icon'
import { ListRow, ROW } from '@/components/list-row'
import { Money } from '@/components/money'
import { Section } from '@/components/page'
import { wholeMoney } from '@/lib/format'
import { activityLink } from '@/lib/links'
import { useLook } from '@/lib/queries'
import type { LookCard } from '@/lib/types'

/** The app needs this many full months before it says what is usual. */
const ENOUGH = 3

function Card({ card, currency, month }: { card: LookCard; currency: string; month: string }) {
  const category = card.kind === 'category'
  const detail = category ? 'More than usual' : card.kind === 'bill' ? 'Went up' : `Largest in ${card.category}`
  return (
    <Link to={activityLink({ month, [category ? 'category' : 'shop']: card.name })} className={ROW}>
      <ListRow icon={card.kind === 'bill' ? TrendingUp : undefined} badge={card.kind !== 'bill' && <CategoryIcon name={card.category ?? card.name} />}
        name={card.name} detail={detail}>
        <span className="grid justify-items-end">
          <Money amount={card.amount} currency={card.currency ?? currency} whole={category} />
          <span className="text-sm text-muted-foreground">
            {category ? 'usually' : 'was'} {category ? wholeMoney(card.usual, currency) : <Money amount={card.usual} currency={card.currency ?? currency} className="font-normal" />}
          </span>
        </span>
      </ListRow>
    </Link>
  )
}

/** At most two things of the month. */
export function WorthALook({ month }: { month: string }) {
  const { data } = useLook(month)
  if (!data) return null
  const { cards, months_used: used, currency } = data
  return (
    <Section title="Worth a look">
      {cards.length > 0 ? <div>{cards.map((card) => <Card key={card.kind + card.name} card={card} currency={currency} month={month} />)}</div> : (
        <p className="px-4 text-sm text-muted-foreground">
          {used < ENOUGH ? `Not enough history yet: ${used} of ${ENOUGH} full months.` : 'Nothing unusual.'}
        </p>
      )}
    </Section>
  )
}

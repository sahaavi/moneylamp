/** The first letter of a name in a circle. */
export function PersonBadge({ name }: { name: string }) {
  return (
    <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-accent font-medium text-accent-foreground">
      {name.slice(0, 1).toUpperCase()}
    </span>
  )
}

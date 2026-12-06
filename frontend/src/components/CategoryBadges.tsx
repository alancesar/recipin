import type { Category } from '../api/types'
import { cx } from './ui'

interface Props {
  categories: Category[]
  className?: string
}

/** Uma etiqueta por categoria (o design usa o estilo "secondary"). */
export function CategoryBadges({ categories, className }: Props) {
  if (!categories.length) return null
  return (
    <ul className={cx('flex flex-wrap gap-2', className)} aria-label="Categorias">
      {categories.map(({ name, slug }) => (
        <li
          key={slug}
          className="inline-flex h-6 items-center rounded-full bg-secondary px-[10px] text-xs leading-4 font-medium text-secondary-foreground"
        >
          {name}
        </li>
      ))}
    </ul>
  )
}

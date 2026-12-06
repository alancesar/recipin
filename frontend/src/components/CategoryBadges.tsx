import { Link } from 'react-router'
import type { Category } from '../api/types'
import { cx } from './ui'

interface Props {
  categories: Category[]
  /** Leva para a lista de receitas filtrada pela categoria. Não usar dentro de outro link. */
  linked?: boolean
  className?: string
}

const badge =
  'inline-flex h-6 items-center rounded-full bg-secondary px-[10px] text-xs leading-4 font-medium text-secondary-foreground'

/** Uma etiqueta por categoria (o design usa o estilo "secondary"). */
export function CategoryBadges({ categories, linked, className }: Props) {
  if (!categories.length) return null
  return (
    <ul className={cx('flex flex-wrap gap-2', className)} aria-label="Categorias">
      {categories.map(({ name, slug }) => (
        <li key={slug} className="flex">
          {linked ? (
            <Link
              to={`/receitas?categoria=${encodeURIComponent(slug)}`}
              className={cx(badge, 'transition-colors hover:bg-[#dfe4cf]')}
            >
              {name}
            </Link>
          ) : (
            <span className={badge}>{name}</span>
          )}
        </li>
      ))}
    </ul>
  )
}

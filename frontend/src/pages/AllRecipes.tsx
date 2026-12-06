import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ChevronLeft, Search, Star, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api, type RecipeFilters } from '../api/client'
import type { RecipeSummary } from '../api/types'
import { RecipeImage } from '../components/RecipeImage'
import { btn, cx } from '../components/ui'
import { formatMinutes, formatRating, plural, siteName } from '../lib/format'
import { ErrorState } from './ErrorState'

// URL parameters are in Portuguese (they are part of the UI); the API uses the English names.
const PARAMS = { q: 'q', category: 'categoria', author: 'autor', site: 'site' } as const

export function AllRecipes() {
  const [params, setParams] = useSearchParams()
  const filters: RecipeFilters = {
    q: params.get(PARAMS.q) ?? undefined,
    category: params.get(PARAMS.category) ?? undefined,
    author: params.get(PARAMS.author) ?? undefined,
    site: params.get(PARAMS.site) ?? undefined,
  }
  const hasFilters = Object.values(filters).some(Boolean)

  const recipes = useQuery({
    queryKey: ['recipes', filters],
    queryFn: () => api.listRecipes(filters),
    placeholderData: keepPreviousData,
  })
  const categories = useQuery({ queryKey: ['categories'], queryFn: api.listCategories })
  const sites = useQuery({ queryKey: ['sites'], queryFn: api.listSites })
  const authors = useQuery({ queryKey: ['authors'], queryFn: api.listAuthors, enabled: !!filters.author })

  const setParam = (key: keyof typeof PARAMS, value: string | undefined) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(PARAMS[key], value)
        else next.delete(PARAMS[key])
        return next
      },
      { replace: key === 'q' },
    )
  }

  const [query, setQuery] = useState(filters.q ?? '')
  const clearAll = () => {
    setQuery('')
    setParams({})
  }

  const authorName = authors.data?.find((a) => a.slug === filters.author)?.name ?? filters.author

  return (
    <div className="mx-auto max-w-6xl px-5 pb-24 md:px-8 xl:px-0">
      <Link
        to="/"
        className="flex items-center gap-[6px] pt-6 text-sm leading-[18px] font-medium text-muted-foreground md:hidden"
      >
        <ChevronLeft size={16} />
        Biblioteca
      </Link>

      <header className="flex flex-col gap-[6px] pt-6 pb-6 md:flex-row md:items-end md:justify-between md:pt-14 md:pb-8">
        <div className="flex flex-col gap-[6px]">
          <p className="text-xs leading-4 font-medium tracking-wide text-muted-foreground uppercase">Sua biblioteca</p>
          <h1 className="font-serif text-[40px] leading-[44px] font-semibold tracking-tight text-black md:text-[56px] md:leading-[60px]">
            Todas as receitas
          </h1>
        </div>
        {recipes.data && (
          <p className="text-sm leading-[18px] text-muted-foreground md:pb-2" aria-live="polite">
            {hasFilters
              ? plural(recipes.data.count, 'receita encontrada', 'receitas encontradas')
              : plural(recipes.data.count, 'receita', 'receitas')}
          </p>
        )}
      </header>

      <div className="flex flex-col gap-4 pb-6">
        <div className="flex flex-col gap-3 md:flex-row">
          <SearchBox value={query} onChange={setQuery} onCommit={(v) => setParam('q', v.trim() || undefined)} />
          {sites.data && sites.data.length > 1 && (
            <label className="flex h-11 shrink-0 items-center gap-2 rounded-md border border-input px-3 text-sm md:w-56">
              <span className="text-muted-foreground">Site</span>
              <select
                value={filters.site ?? ''}
                onChange={(e) => setParam('site', e.target.value || undefined)}
                className="min-w-0 flex-1 bg-transparent font-medium text-foreground outline-none"
              >
                <option value="">Todos</option>
                {sites.data.map((s) => (
                  <option key={s.slug} value={s.slug}>
                    {s.name} ({s.count})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {categories.data && categories.data.length > 0 && (
          <div
            role="group"
            aria-label="Filtrar por categoria"
            className="-mx-5 flex gap-2 overflow-x-auto px-5 pb-1 [scrollbar-width:none] md:mx-0 md:flex-wrap md:overflow-visible md:px-0"
          >
            <Chip active={!filters.category} onClick={() => setParam('category', undefined)}>
              Todas
            </Chip>
            {categories.data.map((c) => (
              <Chip
                key={c.slug}
                active={filters.category === c.slug}
                onClick={() => setParam('category', filters.category === c.slug ? undefined : c.slug)}
              >
                {c.name} <span className="opacity-60">{c.count}</span>
              </Chip>
            ))}
          </div>
        )}

        {filters.author && (
          <div className="flex">
            <span className="inline-flex h-8 items-center gap-1 rounded-full bg-primary pr-1 pl-3 text-sm font-medium text-primary-foreground">
              Autor: {authorName}
              <button
                type="button"
                aria-label="Remover filtro de autor"
                onClick={() => setParam('author', undefined)}
                className="flex size-6 items-center justify-center rounded-full hover:bg-white/15"
              >
                <X size={14} />
              </button>
            </span>
          </div>
        )}
      </div>

      {recipes.isError ? (
        <ErrorState title="Não conseguimos carregar as receitas" onRetry={() => recipes.refetch()} />
      ) : recipes.isPending ? (
        <ListSkeleton />
      ) : recipes.data.items.length === 0 ? (
        <div className="flex flex-col items-start gap-4 border-t border-border pt-10">
          <h2 className="font-serif text-[28px] leading-8 font-semibold tracking-[-0.01em] text-black">
            {hasFilters ? 'Nenhuma receita encontrada' : 'Nenhuma receita guardada ainda'}
          </h2>
          <p className="text-base leading-6 text-muted-foreground">
            {hasFilters ? 'Tente outro termo ou remova os filtros.' : 'Adicione a primeira pelo botão "Adicionar receita".'}
          </p>
          {hasFilters && (
            <button type="button" onClick={clearAll} className={cx(btn.outline, 'h-10')}>
              Limpar filtros
            </button>
          )}
        </div>
      ) : (
        <ul className={cx('border-t border-border transition-opacity', recipes.isPlaceholderData && 'opacity-60')}>
          {recipes.data.items.map((r) => (
            <li key={r.id} className="border-b border-border">
              <CompactRow recipe={r} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function SearchBox({
  value,
  onChange,
  onCommit,
}: {
  value: string
  onChange: (v: string) => void
  onCommit: (v: string) => void
}) {
  // Applies the search to the URL only after the user stops typing
  const commit = useRef(onCommit)
  useEffect(() => {
    commit.current = onCommit
  })
  useEffect(() => {
    const t = setTimeout(() => commit.current(value), 250)
    return () => clearTimeout(t)
  }, [value])

  return (
    <div className="flex h-11 shrink-0 items-center gap-2 md:flex-1 rounded-md border border-input px-3 transition-shadow focus-within:border-ring focus-within:shadow-[0_0_0_3px_color-mix(in_oklab,var(--color-ring)_30%,transparent)] md:max-w-md">
      <Search size={16} className="shrink-0 text-muted-foreground" />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Buscar pelo nome"
        aria-label="Buscar receitas pelo nome"
        className="min-w-0 flex-1 bg-transparent text-[16px] leading-[18px] text-foreground outline-none placeholder:text-muted-foreground/80 md:text-[15px] [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button
          type="button"
          aria-label="Limpar busca"
          onClick={() => onChange('')}
          className="flex size-6 items-center justify-center rounded-full text-muted-foreground hover:bg-muted"
        >
          <X size={14} />
        </button>
      )}
    </div>
  )
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cx(
        'inline-flex h-8 shrink-0 items-center gap-1 rounded-full border px-3 text-sm leading-4 font-medium whitespace-nowrap transition-colors',
        active
          ? 'border-primary bg-primary text-primary-foreground'
          : 'border-border bg-background text-foreground hover:bg-muted',
      )}
    >
      {children}
    </button>
  )
}

function CompactRow({ recipe }: { recipe: RecipeSummary }) {
  const time = formatMinutes(recipe.total_time)
  const categories = recipe.categories.map((c) => c.name).join(', ')
  return (
    <Link to={`/receitas/${recipe.id}`} className="group flex items-center gap-4 py-3 md:gap-5">
      <RecipeImage src={recipe.image} seed={recipe.id} className="size-14 rounded-md" />
      <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
        <h2 className="truncate text-base leading-5 font-semibold text-black group-hover:underline group-hover:decoration-1 group-hover:underline-offset-4">
          {recipe.title}
        </h2>
        <p className="truncate text-[13px] leading-4 text-muted-foreground">
          {siteName(recipe)}
          {time && <span className="md:hidden"> · {time}</span>}
          {categories && ` · ${categories}`}
        </p>
      </div>
      <span className="hidden w-24 shrink-0 text-right text-sm text-muted-foreground tabular-nums md:block">{time}</span>
      <span className="hidden w-14 shrink-0 items-center justify-end gap-1 text-sm font-medium text-foreground tabular-nums md:flex">
        {recipe.rating != null && (
          <>
            <Star size={13} className="fill-rating text-rating" strokeWidth={0} aria-hidden />
            {formatRating(recipe.rating)}
          </>
        )}
      </span>
    </Link>
  )
}

function ListSkeleton() {
  return (
    <ul aria-busy="true" aria-label="Carregando receitas" className="border-t border-border">
      {[0, 1, 2, 3, 4].map((i) => (
        <li key={i} className="flex items-center gap-4 border-b border-border py-3">
          <div className="skeleton size-14 rounded-md" />
          <div className="flex flex-1 flex-col gap-2">
            <div className="skeleton h-4 w-1/2 rounded" />
            <div className="skeleton h-3 w-1/3 rounded" />
          </div>
        </li>
      ))}
    </ul>
  )
}

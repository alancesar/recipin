import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Check, ChevronLeft, Star } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { ApiError, api } from '../api/client'
import type { IngredientGroup, InstructionGroup, Recipe } from '../api/types'
import { CategoryBadges } from '../components/CategoryBadges'
import { RecipeImage } from '../components/RecipeImage'
import { Toast } from '../components/Toast'
import { btn, cx } from '../components/ui'
import {
  distinctAuthor,
  formatCount,
  formatHeading,
  formatMinutes,
  formatRating,
  formatYields,
  hostOf,
  siteName,
} from '../lib/format'
import { useCheckedIngredients } from '../lib/useCheckedIngredients'
import { ErrorState } from './ErrorState'

export function RecipePage() {
  const { id } = useParams()
  const recipeId = Number(id)
  const { data, isPending, error, refetch } = useQuery<Recipe, ApiError>({
    queryKey: ['recipe', recipeId],
    queryFn: () => api.getRecipe(recipeId),
    enabled: Number.isInteger(recipeId),
    retry: (count, err) => err.code !== 'not_found' && count < 2,
  })

  if (!Number.isInteger(recipeId) || error?.code === 'not_found')
    return <ErrorState title="Receita não encontrada" body="Ela pode ter sido removida ou o link está errado." backHome />
  if (error) return <ErrorState title="Não conseguimos abrir a receita" onRetry={() => refetch()} backHome />
  if (isPending) return <RecipeSkeleton />

  return <RecipeView recipe={data} />
}

/**
 * Shows the "Receita salva" toast once after an import, which navigates here with `{ saved: true }`.
 * The router state is cleared right away, so a reload or going back and forward doesn't show it again.
 */
function useSavedToast() {
  const location = useLocation()
  const navigate = useNavigate()
  const saved = (location.state as { saved?: boolean } | null)?.saved === true
  // Key of the navigation that brought the toast; it also covers importing from another
  // recipe page, where this component doesn't remount
  const [toastKey, setToastKey] = useState<string | null>(null)
  if (saved && toastKey !== location.key) setToastKey(location.key)

  useEffect(() => {
    if (saved) navigate(location.pathname, { replace: true, state: null })
  }, [saved, navigate, location.pathname])

  const close = useCallback(() => setToastKey(null), [])
  return [toastKey, close] as const
}

function RecipeView({ recipe }: { recipe: Recipe }) {
  const { checked, toggle } = useCheckedIngredients(recipe.id)
  const [tab, setTab] = useState<'ingredientes' | 'preparo'>('ingredientes')
  const [savedToastKey, closeSaved] = useSavedToast()

  const meta = [
    { label: 'Preparo', value: formatMinutes(recipe.prep_time) },
    { label: 'Cozimento', value: formatMinutes(recipe.cook_time) },
    { label: 'Total', value: formatMinutes(recipe.total_time) },
    { label: 'Rende', value: formatYields(recipe.yields) },
  ].filter((m): m is { label: string; value: string } => !!m.value)

  const ingredients = (
    <Ingredients groups={recipe.ingredient_groups} checked={checked} onToggle={toggle} total={recipe.ingredients_count} />
  )
  const instructions = <Instructions groups={recipe.instruction_groups} />
  const source = recipe.canonical_url && <SourceCard url={recipe.canonical_url} />

  return (
    <article className="pb-10 md:pb-24">
      {savedToastKey && (
        <Toast
          key={savedToastKey}
          title="Receita salva"
          body={`${recipe.title} está na sua biblioteca.`}
          onClose={closeSaved}
        />
      )}

      {/* Mobile hero: edge-to-edge image with a back button */}
      <RecipeImage src={recipe.image} seed={recipe.id} className="h-[320px] md:hidden">
        <div className="absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-black/30 to-transparent" />
        <Link
          to="/"
          aria-label="Voltar para a biblioteca"
          className="absolute top-[max(16px,env(safe-area-inset-top))] left-4 flex size-10 items-center justify-center rounded-full bg-white/92 text-foreground"
        >
          <ChevronLeft size={18} />
        </Link>
        <div className="absolute inset-x-0 bottom-0 h-5 rounded-t-[20px] bg-background" />
      </RecipeImage>

      <div className="mx-auto max-w-6xl md:px-8 xl:px-0">
        <div className="flex flex-col gap-5 px-5 pt-1 md:px-0 md:pt-8 md:pb-14 lg:flex-row lg:gap-16">
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            <Link
              to="/"
              className="hidden items-center gap-[6px] self-start text-sm leading-[18px] font-medium text-muted-foreground hover:text-foreground md:flex"
            >
              <ChevronLeft size={16} />
              Biblioteca
            </Link>

            <header className="flex flex-col gap-[10px] md:gap-[14px] md:pt-6">
              <CategoryBadges categories={recipe.categories} linked />
              <h1 className="font-serif text-[40px] leading-[42px] font-semibold tracking-tight text-black md:text-[64px] md:leading-[68px] xl:text-[80px] xl:leading-[80px] xl:tracking-[-0.03em]">
                {recipe.title}
              </h1>
              <RatingLine recipe={recipe} />
            </header>

            <div className="md:hidden">
              <MetaStrip items={meta} compact />
            </div>

            {recipe.description && <Description text={recipe.description} />}

            <div className="hidden md:block md:pt-2">
              <MetaStrip items={meta} />
            </div>
          </div>

          <RecipeImage
            src={recipe.image}
            seed={recipe.id}
            className="hidden h-[460px] rounded-[16px] md:block lg:w-[560px] lg:shrink-0"
          />
        </div>
      </div>

      {/* Mobile: tabs */}
      <div className="flex flex-col gap-5 px-5 pt-5 md:hidden">
        <div role="tablist" aria-label="Seções da receita" className="flex rounded-lg bg-muted p-1">
          {(['ingredientes', 'preparo'] as const).map((t) => (
            <button
              key={t}
              role="tab"
              type="button"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={cx(
                'h-8 flex-1 rounded-[7px] text-sm leading-[18px] font-medium transition-colors',
                tab === t ? 'bg-background text-black shadow-[0_1px_2px_#1B1E1614]' : 'text-muted-foreground',
              )}
            >
              {t === 'ingredientes' ? 'Ingredientes' : 'Preparo'}
            </button>
          ))}
        </div>
        {tab === 'ingredientes' ? (
          ingredients
        ) : (
          <div className="flex flex-col gap-9">
            {instructions}
            {source}
          </div>
        )}
      </div>

      {/* Desktop: two columns */}
      <div className="hidden border-t border-border md:block">
        <div className="mx-auto flex max-w-6xl gap-12 px-8 pt-14 lg:gap-20 xl:px-0">
          <aside className="w-[340px] shrink-0 lg:w-[400px]">
            <div className="sticky top-[96px] flex flex-col gap-5 rounded-[16px] bg-muted p-7">
              <div className="flex items-baseline justify-between">
                <h2 className="text-xs leading-4 font-semibold tracking-wide text-muted-foreground uppercase">Ingredientes</h2>
                <span className="text-[13px] leading-4 text-muted-foreground">
                  {countChecked(recipe.ingredient_groups, checked)} de {recipe.ingredients_count} separados
                </span>
              </div>
              {ingredients}
            </div>
          </aside>
          <div className="flex max-w-[640px] min-w-0 flex-1 flex-col gap-9">
            <h2 className="pt-7 text-xs leading-4 font-semibold tracking-wide text-muted-foreground uppercase">
              Modo de preparo
            </h2>
            {instructions}
            {source}
          </div>
        </div>
      </div>
    </article>
  )
}

const itemKey = (g: number, i: number) => `${g}:${i}`

function countChecked(groups: IngredientGroup[], checked: Set<string>, only?: number) {
  let n = 0
  groups.forEach((g, gi) => {
    if (only !== undefined && only !== gi) return
    g.ingredients.forEach((_, ii) => checked.has(itemKey(gi, ii)) && n++)
  })
  return n
}

function RatingLine({ recipe }: { recipe: Recipe }) {
  const source = siteName(recipe)
  const author = distinctAuthor(recipe)
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm leading-[18px] text-muted-foreground md:text-[15px]">
      {recipe.rating != null && (
        <>
          <Star size={16} className="fill-rating text-rating" strokeWidth={0} aria-hidden />
          <span className="font-semibold text-foreground">
            {formatRating(recipe.rating)}
            <span className="sr-only"> de 5</span>
          </span>
          {recipe.ratings_count != null && (
            <span>
              ({formatCount(recipe.ratings_count)}
              <span className="hidden md:inline"> avaliações</span>)
            </span>
          )}
          {source && <span aria-hidden>·</span>}
        </>
      )}
      {source &&
        (recipe.canonical_url ? (
          <a
            href={recipe.canonical_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 underline decoration-1 underline-offset-[3px] hover:text-foreground"
          >
            {source}
            <ArrowUpRight size={13} className="hidden md:block" />
          </a>
        ) : (
          <span>{source}</span>
        ))}
      {author && (
        <>
          <span aria-hidden>·</span>
          <span>
            por{' '}
            <Link
              to={`/receitas?autor=${encodeURIComponent(author.slug)}`}
              className="underline decoration-1 underline-offset-[3px] hover:text-foreground"
            >
              {author.name}
            </Link>
          </span>
        </>
      )}
    </div>
  )
}

function MetaStrip({ items, compact }: { items: { label: string; value: string }[]; compact?: boolean }) {
  if (!items.length) return null
  return (
    <dl className={cx('flex', compact ? 'border-y border-border py-[14px]' : 'gap-10')}>
      {items.map((m, i) => (
        <div
          key={m.label}
          className={cx(
            'flex flex-col gap-[2px]',
            compact && 'flex-1',
            i > 0 && 'border-l border-border',
            i > 0 && (compact ? 'pl-4' : 'pl-10'),
          )}
        >
          <dt className="text-[11px] leading-[14px] font-medium tracking-wide text-muted-foreground uppercase">{m.label}</dt>
          <dd
            className={cx(
              'font-semibold text-black',
              compact ? 'text-[17px] leading-[22px]' : 'text-[22px] leading-lg',
            )}
          >
            {m.value}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function Description({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false)
  const long = text.length > 160
  return (
    <div className="text-[15px] leading-[23px] text-muted-foreground md:max-w-[520px] md:text-[17px] md:leading-[27px]">
      <p className={cx(!expanded && long && 'line-clamp-3 md:line-clamp-4')}>{text}</p>
      {long && (
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="mt-1 font-medium text-primary hover:underline"
        >
          {expanded ? 'ler menos' : 'ler mais'}
        </button>
      )}
    </div>
  )
}

interface IngredientsProps {
  groups: IngredientGroup[]
  checked: Set<string>
  onToggle: (key: string) => void
  total: number
}

function Ingredients({ groups, checked, onToggle }: IngredientsProps) {
  return (
    <div className="flex flex-col gap-2">
      {groups.map((g, gi) => (
        <section key={gi} className={cx('flex flex-col gap-1', gi > 0 && 'pt-2')}>
          {g.name && (
            <div className="flex items-baseline justify-between pb-[6px]">
              <h3 className="font-serif text-[22px] leading-lg font-semibold text-black">{formatHeading(g.name)}</h3>
              <span className="text-[13px] leading-4 text-muted-foreground">
                {countChecked(groups, checked, gi)} de {g.ingredients.length}
              </span>
            </div>
          )}
          <ul>
            {g.ingredients.map((ing, ii) => {
              const key = itemKey(gi, ii)
              const on = checked.has(key)
              return (
                <li key={key} className="border-b border-border last:border-b-0">
                  <label className="flex cursor-pointer items-center gap-3 py-[9px]">
                    <input type="checkbox" checked={on} onChange={() => onToggle(key)} className="peer sr-only" />
                    <span
                      aria-hidden
                      className={cx(
                        'flex size-[18px] shrink-0 items-center justify-center rounded-[5px] transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring',
                        on ? 'bg-primary' : 'border-[1.5px] border-input bg-background',
                      )}
                    >
                      {on && <Check size={12} strokeWidth={3} color="#fff" />}
                    </span>
                    <span
                      className={cx(
                        'text-[15px] leading-[22px] transition-colors',
                        on ? 'text-muted-foreground line-through decoration-1' : 'text-black',
                      )}
                    >
                      {ing}
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}

function Instructions({ groups }: { groups: InstructionGroup[] }) {
  if (!groups.length) return <p className="text-muted-foreground">Essa receita não tem modo de preparo.</p>
  return (
    <>
      {groups.map((g, gi) => (
        <section key={gi} className={cx('flex flex-col gap-[22px]', gi > 0 && 'pt-3')}>
          {g.name && (
            <h3 className="font-serif text-[22px] leading-lg font-semibold text-black md:text-[28px] md:leading-[34px]">
              {formatHeading(g.name)}
            </h3>
          )}
          <ol className="flex flex-col gap-[22px]">
            {g.steps.map((step, si) => (
              <li key={si} className="flex gap-[14px]">
                <span className="w-7 shrink-0 font-serif text-[22px] leading-[27px] font-semibold text-primary">
                  {si + 1}
                </span>
                <p className="flex-1 text-base leading-[25px] text-black md:text-[17px] md:leading-[27px]">{step}</p>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </>
  )
}

function SourceCard({ url }: { url: string }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg bg-muted p-4">
      <div className="flex min-w-0 flex-col gap-[2px]">
        <span className="text-xs leading-4 text-muted-foreground">Receita original</span>
        <span className="truncate text-sm leading-[18px] font-medium text-black">{hostOf(url) ?? url}</span>
      </div>
      <a href={url} target="_blank" rel="noreferrer" className={cx(btn.outline, 'h-9 shrink-0 px-[14px]')}>
        Abrir
        <ArrowUpRight size={14} />
      </a>
    </div>
  )
}

function RecipeSkeleton() {
  return (
    <div aria-busy="true" aria-label="Carregando receita">
      <div className="skeleton h-[320px] md:hidden" />
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-5 pt-6 md:px-8 md:pt-16 lg:flex-row lg:gap-16 xl:px-0">
        <div className="flex flex-1 flex-col gap-4">
          <div className="skeleton h-6 w-32 rounded-full" />
          <div className="skeleton h-12 w-4/5 rounded-md md:h-20" />
          <div className="skeleton h-4 w-1/2 rounded" />
          <div className="skeleton h-20 w-full rounded-md" />
        </div>
        <div className="skeleton hidden h-[460px] rounded-[16px] md:block lg:w-[560px]" />
      </div>
    </div>
  )
}

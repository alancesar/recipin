import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BookPlus, ChevronRight, Plus, Star } from 'lucide-react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { RecipeSummary } from '../api/types'
import { useAddRecipe } from '../components/AddRecipeContext'
import { AccountLink } from '../components/Avatar'
import { CategoryBadges } from '../components/CategoryBadges'
import { RecipeImage } from '../components/RecipeImage'
import { btn, cx } from '../components/ui'
import { formatMinutes, formatRating, formatYields, isJustNow, plural, siteName } from '../lib/format'
import { ErrorState } from './ErrorState'

/** Home page: the featured recipe plus 3 more; the rest is at /receitas. */
const HOME_LIMIT = 4

export function Library() {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['recipes', { limit: HOME_LIMIT }],
    queryFn: () => api.listRecipes({ limit: HOME_LIMIT }),
  })

  if (isPending) return <LibrarySkeleton />
  if (isError) return <ErrorState title="Não conseguimos carregar suas receitas" onRetry={() => refetch()} />
  if (data.count === 0) return <EmptyLibrary />

  const [featured, ...rest] = data.items
  return (
    <div className="mx-auto max-w-6xl pb-32 md:px-8 md:pb-20 xl:px-0">
      <PageHeader count={data.count} />

      <div className="flex flex-col gap-6 lg:flex-row lg:gap-12">
        <FeaturedCard recipe={featured} />
        {rest.length > 0 && (
          <div className="flex flex-col px-5 md:px-0 lg:min-w-0 lg:flex-1">
            <ul className="flex flex-col">
              {rest.map((r) => (
                <li key={r.id} className="border-t border-border md:border-t-0 md:border-b md:last:border-b-0">
                  <ListRow recipe={r} />
                </li>
              ))}
            </ul>
            {data.count > data.items.length && <SeeAllLink count={data.count} />}
          </div>
        )}
      </div>

      <MobileAddButton />
    </div>
  )
}

function PageHeader({ count }: { count: number }) {
  const label = plural(count, 'receita guardada', 'receitas guardadas')
  return (
    <>
      {/* mobile */}
      <div className="flex items-end justify-between gap-4 px-5 pt-8 pb-5 md:hidden">
        <div className="flex flex-col gap-1">
          <p className="text-xs leading-4 font-medium tracking-wide text-muted-foreground uppercase">{label}</p>
          <h1 className="font-serif text-[40px] leading-[44px] font-semibold tracking-tight text-black">Receitas</h1>
        </div>
        <AccountLink className="mb-1" />
      </div>
      {/* desktop */}
      <div className="hidden items-end justify-between pt-14 pb-8 md:flex">
        <div className="flex flex-col gap-[6px]">
          <p className="text-xs leading-4 font-medium tracking-wide text-muted-foreground uppercase">Sua biblioteca</p>
          <h1 className="font-serif text-[64px] leading-[68px] font-semibold tracking-tight text-black">{label}</h1>
        </div>
        <p className="pb-2 text-sm leading-[18px] text-muted-foreground">Mais recentes primeiro</p>
      </div>
    </>
  )
}

function MetaLine({ recipe, withYields, className }: { recipe: RecipeSummary; withYields: boolean; className?: string }) {
  const parts = [siteName(recipe), formatMinutes(recipe.total_time), withYields ? formatYields(recipe.yields) : null].filter(
    Boolean,
  ) as string[]
  return (
    <div className={cx('flex flex-wrap items-center gap-x-2 gap-y-1 text-muted-foreground', className)}>
      {parts.map((p, i) => (
        <span key={i} className="contents">
          {i > 0 && <span aria-hidden>·</span>}
          <span>{p}</span>
        </span>
      ))}
      {recipe.rating != null && (
        <>
          {parts.length > 0 && <span aria-hidden>·</span>}
          <span className="inline-flex items-center gap-[6px] font-medium text-foreground">
            <Star size={14} className="fill-rating text-rating" strokeWidth={0} aria-hidden />
            <span>
              {formatRating(recipe.rating)}
              <span className="sr-only"> de 5</span>
            </span>
          </span>
        </>
      )}
    </div>
  )
}

function FeaturedCard({ recipe }: { recipe: RecipeSummary }) {
  return (
    <Link
      to={`/receitas/${recipe.id}`}
      className="group flex flex-col gap-3 px-5 md:px-0 lg:w-[620px] lg:shrink-0 lg:gap-4"
    >
      <RecipeImage
        src={recipe.image}
        seed={recipe.id}
        className="h-[220px] rounded-xl md:h-[400px] [&_img]:transition-transform [&_img]:duration-500 group-hover:[&_img]:scale-[1.02]"
      >
        <span className="absolute top-3 left-3 flex h-6 items-center rounded-full bg-white/92 px-[10px] text-xs leading-4 font-medium text-foreground md:top-4 md:left-4 md:h-[26px] md:px-3">
          {isJustNow(recipe.created_at) ? 'Adicionada agora' : 'Mais recente'}
        </span>
      </RecipeImage>
      <div className="flex flex-col gap-1 md:gap-[6px]">
        <CategoryBadges categories={recipe.categories} className="hidden md:flex" />
        <h2 className="font-serif text-[26px] leading-[30px] font-semibold tracking-[-0.01em] text-black md:text-4xl md:leading-10 md:tracking-tight">
          {recipe.title}
        </h2>
        <MetaLine recipe={recipe} withYields className="text-sm leading-[18px] md:text-[15px]" />
      </div>
    </Link>
  )
}

function ListRow({ recipe }: { recipe: RecipeSummary }) {
  return (
    <Link
      to={`/receitas/${recipe.id}`}
      className="group flex items-center gap-[14px] py-3 md:gap-5 md:py-5"
    >
      <RecipeImage src={recipe.image} seed={recipe.id} className="size-16 rounded-lg md:size-[112px] md:rounded-[12px]" />
      <div className="flex min-w-0 flex-1 flex-col gap-[3px] md:gap-[6px]">
        <h3 className="text-base leading-5 font-semibold text-black md:font-serif md:text-[22px] md:leading-[26px] md:group-hover:underline md:group-hover:decoration-1 md:group-hover:underline-offset-4">
          {recipe.title}
        </h3>
        <MetaLine recipe={{ ...recipe, rating: null }} withYields={false} className="text-[13px] leading-4 md:hidden" />
        <MetaLine recipe={{ ...recipe, rating: null }} withYields className="hidden text-sm leading-[18px] md:flex" />
      </div>
      <ChevronRight size={16} className="shrink-0 text-muted-foreground md:hidden" />
    </Link>
  )
}

function SeeAllLink({ count }: { count: number }) {
  return (
    <Link
      to="/receitas"
      className="group mt-2 flex items-center justify-between border-t border-border py-4 text-[15px] leading-5 font-medium text-primary md:mt-0 md:pt-5"
    >
      Ver todas as {count} receitas
      <ArrowRight size={16} className="transition-transform group-hover:translate-x-0.5" />
    </Link>
  )
}

function MobileAddButton() {
  const { open } = useAddRecipe()
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-10 bg-gradient-to-t from-background via-background/80 to-transparent px-5 pt-6 pb-[max(34px,env(safe-area-inset-bottom))] md:hidden">
      <button
        type="button"
        onClick={open}
        className={cx(btn.primary, 'pointer-events-auto h-[52px] w-full rounded-[12px] text-base shadow-[0_8px_24px_#44572B47]')}
      >
        <Plus size={18} />
        Adicionar receita
      </button>
    </div>
  )
}

function EmptyLibrary() {
  const { open } = useAddRecipe()
  return (
    <div className="mx-auto max-w-6xl md:px-8 xl:px-0">
      <div className="flex items-end justify-between gap-4 px-5 pt-8 pb-5 md:px-0 md:pt-14">
        <div className="flex flex-col gap-1">
          <p className="text-xs leading-4 font-medium tracking-wide text-muted-foreground uppercase">Sua biblioteca</p>
          <h1 className="font-serif text-[40px] leading-[44px] font-semibold tracking-tight text-black md:text-[64px] md:leading-[68px]">
            Receitas
          </h1>
        </div>
        <AccountLink className="mb-1 md:hidden" />
      </div>
      <div className="flex max-w-md flex-col gap-6 px-5 pt-12 md:px-0">
        <div className="flex size-24 items-center justify-center rounded-full bg-secondary">
          <BookPlus size={44} strokeWidth={1.5} className="text-primary" />
        </div>
        <div className="flex flex-col gap-[10px]">
          <h2 className="font-serif text-[28px] leading-8 font-semibold tracking-[-0.01em] text-black">
            Guarde a primeira receita
          </h2>
          <p className="text-base leading-6 text-muted-foreground">
            Cole o link de uma receita de qualquer site. A gente separa ingredientes e modo de preparo — sem anúncios,
            sem história da avó.
          </p>
        </div>
        <button type="button" onClick={open} className={cx(btn.primary, 'h-12 rounded-lg text-base md:self-start md:px-6')}>
          <Plus size={18} />
          Adicionar receita
        </button>
        <p className="text-[13px] leading-5 text-muted-foreground">
          Funciona com TudoGostoso, Panelinha, BBC Good Food e centenas de outros sites.
        </p>
      </div>
    </div>
  )
}

function LibrarySkeleton() {
  return (
    <div aria-busy="true" aria-label="Carregando receitas" className="mx-auto max-w-6xl md:px-8 xl:px-0">
      <div className="flex flex-col gap-3 px-5 pt-8 pb-5 md:px-0 md:pt-14 md:pb-8">
        <div className="skeleton h-3 w-28 rounded" />
        <div className="skeleton h-11 w-2/3 rounded-md md:h-16" />
      </div>
      <div className="flex flex-col gap-6 px-5 md:px-0 lg:flex-row lg:gap-12">
        <div className="flex flex-col gap-4 lg:w-[620px]">
          <div className="skeleton h-[220px] rounded-xl md:h-[400px]" />
          <div className="skeleton h-8 w-1/2 rounded-md" />
          <div className="skeleton h-4 w-1/3 rounded" />
        </div>
        <div className="flex flex-1 flex-col gap-5">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex items-center gap-5">
              <div className="skeleton size-16 rounded-lg md:size-[112px] md:rounded-[12px]" />
              <div className="flex flex-1 flex-col gap-2">
                <div className="skeleton h-5 w-3/4 rounded" />
                <div className="skeleton h-3.5 w-1/2 rounded" />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

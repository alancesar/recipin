import { Plus } from 'lucide-react'
import { NavLink } from 'react-router'
import { useAddRecipe } from './AddRecipeContext'
import { Logo } from './Logo'
import { btn, cx } from './ui'

/** Navbar do desktop. No mobile o design não tem barra superior. */
export function AppHeader() {
  const { open } = useAddRecipe()
  return (
    <header className="sticky top-0 z-20 hidden h-[72px] border-b border-border bg-background/95 backdrop-blur md:block">
      <div className="mx-auto flex h-full max-w-6xl items-center justify-between px-8 xl:px-0">
        <Logo />
        <div className="flex items-center gap-6">
          <NavLink
            to="/receitas"
            end
            className={({ isActive }) =>
              cx(
                'text-sm leading-[18px] font-medium transition-colors hover:text-foreground',
                isActive ? 'text-foreground' : 'text-muted-foreground',
              )
            }
          >
            Todas as receitas
          </NavLink>
          <button type="button" onClick={open} className={cx(btn.primary, 'h-10')}>
            <Plus size={16} strokeWidth={2} />
            Adicionar receita
          </button>
        </div>
      </div>
    </header>
  )
}

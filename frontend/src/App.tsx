import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { AddRecipe } from './components/AddRecipe'
import { AddRecipeContext } from './components/AddRecipeContext'
import { AppHeader } from './components/AppHeader'
import { NavigationToast } from './components/NavigationToast'
import { MeContext, useSession } from './lib/session'
import { Account } from './pages/Account'
import { AllRecipes } from './pages/AllRecipes'
import { Library } from './pages/Library'
import { Login } from './pages/Login'
import { RecipePage } from './pages/RecipePage'
import { ErrorState } from './pages/ErrorState'
import { Welcome } from './pages/Welcome'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

/** Decides what comes before the app: login, when it is configured, or the welcome page. */
export default function App() {
  const { data: session, isError, refetch } = useSession()

  if (isError) return <ErrorState title="Não conseguimos falar com o servidor" onRetry={() => refetch()} />
  if (!session) return null
  if (typeof session === 'string') return <Login expired={session === 'expired'} />
  if (!session.login_enabled && !session.name) return <Welcome />
  return (
    <MeContext.Provider value={session}>
      <Shell />
    </MeContext.Provider>
  )
}

function Shell() {
  const [adding, setAdding] = useState(false)
  const open = useCallback(() => setAdding(true), [])
  const ctx = useMemo(() => ({ open }), [open])

  return (
    <AddRecipeContext.Provider value={ctx}>
      <ScrollToTop />
      <AppHeader />
      <NavigationToast />
      <main>
        <Routes>
          <Route path="/" element={<Library />} />
          <Route path="/receitas" element={<AllRecipes />} />
          <Route path="/receitas/:id" element={<RecipePage />} />
          <Route path="/conta" element={<Account />} />
          <Route path="/entrar" element={<Navigate to="/" replace />} />
          <Route path="*" element={<ErrorState title="Página não encontrada" body="Esse endereço não existe." backHome />} />
        </Routes>
      </main>
      <AddRecipe open={adding} onOpenChange={setAdding} />
    </AddRecipeContext.Provider>
  )
}

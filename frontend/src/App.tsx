import { useCallback, useEffect, useMemo, useState } from 'react'
import { Route, Routes, useLocation } from 'react-router'
import { AddRecipe } from './components/AddRecipe'
import { AddRecipeContext } from './components/AddRecipeContext'
import { AppHeader } from './components/AppHeader'
import { AllRecipes } from './pages/AllRecipes'
import { Library } from './pages/Library'
import { RecipePage } from './pages/RecipePage'
import { ErrorState } from './pages/ErrorState'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

export default function App() {
  const [adding, setAdding] = useState(false)
  const open = useCallback(() => setAdding(true), [])
  const ctx = useMemo(() => ({ open }), [open])

  return (
    <AddRecipeContext.Provider value={ctx}>
      <ScrollToTop />
      <AppHeader />
      <main>
        <Routes>
          <Route path="/" element={<Library />} />
          <Route path="/receitas" element={<AllRecipes />} />
          <Route path="/receitas/:id" element={<RecipePage />} />
          <Route path="*" element={<ErrorState title="Página não encontrada" body="Esse endereço não existe." backHome />} />
        </Routes>
      </main>
      <AddRecipe open={adding} onOpenChange={setAdding} />
    </AddRecipeContext.Provider>
  )
}

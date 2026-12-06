import { createContext, useContext } from 'react'

export const AddRecipeContext = createContext<{ open: () => void }>({ open: () => {} })
export const useAddRecipe = () => useContext(AddRecipeContext)

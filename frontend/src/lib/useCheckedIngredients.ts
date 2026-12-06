import { useCallback, useState } from 'react'

const key = (id: number) => `receitas:separados:${id}`

function load(id: number): Set<string> {
  try {
    const raw = localStorage.getItem(key(id))
    return new Set(raw ? (JSON.parse(raw) as string[]) : [])
  } catch {
    return new Set()
  }
}

/** Ingredientes marcados como separados, guardados por receita no navegador. */
export function useCheckedIngredients(id: number) {
  const [state, setState] = useState(() => ({ id, checked: load(id) }))
  // Trocou de receita: recarrega durante o render, sem efeito
  if (state.id !== id) setState({ id, checked: load(id) })

  const toggle = useCallback(
    (item: string) => {
      setState((prev) => {
        const next = new Set(prev.checked)
        if (next.has(item)) next.delete(item)
        else next.add(item)
        try {
          localStorage.setItem(key(id), JSON.stringify([...next]))
        } catch {
          /* armazenamento indisponível: segue só em memória */
        }
        return { id, checked: next }
      })
    },
    [id],
  )

  return { checked: state.id === id ? state.checked : load(id), toggle }
}

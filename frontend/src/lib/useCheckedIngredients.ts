import { useCallback, useState } from 'react'

const key = (id: number) => `recipes:checked:${id}`

function load(id: number): Set<string> {
  try {
    const raw = localStorage.getItem(key(id))
    return new Set(raw ? (JSON.parse(raw) as string[]) : [])
  } catch {
    return new Set()
  }
}

/** Ingredients checked off as set aside, stored per recipe in the browser. */
export function useCheckedIngredients(id: number) {
  const [state, setState] = useState(() => ({ id, checked: load(id) }))
  // The recipe changed: reload during render, without an effect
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
          /* storage unavailable: keep it in memory only */
        }
        return { id, checked: next }
      })
    },
    [id],
  )

  return { checked: state.id === id ? state.checked : load(id), toggle }
}

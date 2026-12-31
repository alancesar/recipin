import { useCallback, useState } from 'react'
import { useMe } from './session'

function load(key: string): Set<string> {
  try {
    const raw = localStorage.getItem(key)
    return new Set(raw ? (JSON.parse(raw) as string[]) : [])
  } catch {
    return new Set()
  }
}

/** Ingredients checked off as set aside, stored per recipe in the browser (and per person, with login). */
export function useCheckedIngredients(id: number) {
  const me = useMe()
  const key = me.login_enabled ? `recipes:checked:u${me.id}:${id}` : `recipes:checked:${id}`
  const [state, setState] = useState(() => ({ key, checked: load(key) }))
  // The recipe changed: reload during render, without an effect
  if (state.key !== key) setState({ key, checked: load(key) })

  const toggle = useCallback(
    (item: string) => {
      setState((prev) => {
        const next = new Set(prev.checked)
        if (next.has(item)) next.delete(item)
        else next.add(item)
        try {
          localStorage.setItem(key, JSON.stringify([...next]))
        } catch {
          /* storage unavailable: keep it in memory only */
        }
        return { key, checked: next }
      })
    },
    [key],
  )

  return { checked: state.key === key ? state.checked : load(key), toggle }
}

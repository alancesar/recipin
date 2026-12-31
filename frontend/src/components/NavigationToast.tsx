import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Toast } from './Toast'

interface ToastState {
  title: string
  body: string
}

/**
 * Shows once the toast of a navigation made with `{ state: { toast: { title, body } } }`.
 * The router state is cleared right away, so a reload or going back and forward doesn't show it again.
 */
export function NavigationToast() {
  const location = useLocation()
  const navigate = useNavigate()
  const incoming = (location.state as { toast?: ToastState } | null)?.toast
  // Keyed by the navigation that brought it, so a second toast on the same page starts over
  const [shown, setShown] = useState<(ToastState & { key: string }) | null>(null)
  if (incoming && shown?.key !== location.key) setShown({ ...incoming, key: location.key })

  useEffect(() => {
    if (incoming) navigate(location.pathname, { replace: true, state: null })
  }, [incoming, navigate, location.pathname])

  const close = useCallback(() => setShown(null), [])
  // Leaving the page takes its toast along
  const [pathname, setPathname] = useState(location.pathname)
  if (pathname !== location.pathname) {
    setPathname(location.pathname)
    if (!incoming) setShown(null)
  }

  return shown && <Toast key={shown.key} title={shown.title} body={shown.body} onClose={close} />
}

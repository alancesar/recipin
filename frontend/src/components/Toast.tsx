import { Check, X } from 'lucide-react'
import { useEffect } from 'react'

interface Props {
  title: string
  body: string
  onClose: () => void
  /** Closes on its own after this many milliseconds. */
  duration?: number
}

/** Success toast (Paper "Toast / success"): top of the screen on mobile, top right below the navbar on desktop. */
export function Toast({ title, body, onClose, duration = 4000 }: Props) {
  useEffect(() => {
    const timer = window.setTimeout(onClose, duration)
    return () => window.clearTimeout(timer)
  }, [onClose, duration])

  return (
    <div className="pointer-events-none fixed inset-x-0 top-[max(16px,env(safe-area-inset-top))] z-30 md:top-[88px]">
      <div className="mx-auto flex max-w-6xl justify-end px-4 md:px-8 xl:px-0">
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-auto flex w-full animate-toast-in items-center gap-3 rounded-[12px] border border-border bg-background px-4 py-[14px] shadow-[0_8px_24px_#1B1E161F] motion-reduce:animate-none md:w-[380px]"
        >
          <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
            <Check size={12} strokeWidth={3} />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-[2px]">
            <p className="text-sm leading-[18px] font-semibold text-black">{title}</p>
            <p className="text-[13px] leading-4 text-muted-foreground">{body}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar aviso"
            className="flex size-6 shrink-0 items-center justify-center rounded-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <X size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}

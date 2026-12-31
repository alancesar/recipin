import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { api } from '../api/client'
import { SESSION_KEY } from '../lib/session'
import { Alert } from './Alert'
import { btn, cx } from './ui'

/** Same limit as `MeUpdate` in the API. */
const MAX_LENGTH = 80

interface Props {
  initialName?: string
  submitLabel: string
  hint?: string
  /** On desktop, the account page has a smaller button aligned to the left. */
  compact?: boolean
  onSaved?: () => void
}

/** Name of the local user: chosen on the welcome page, changed on the account page. */
export function NameForm({ initialName = '', submitLabel, hint, compact, onSaved }: Props) {
  const id = useId()
  const [name, setName] = useState(initialName)
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: api.updateMe,
    onSuccess: (me) => {
      setName(me.name ?? '')
      queryClient.setQueryData(SESSION_KEY, me)
      onSaved?.()
    },
  })

  const trimmed = name.trim()
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (trimmed && !mutation.isPending) mutation.mutate(trimmed)
  }

  return (
    <form onSubmit={submit} className={cx('flex flex-col', compact ? 'gap-8' : 'gap-5')}>
      <div className="flex flex-col gap-2">
        <label htmlFor={id} className="text-sm leading-[18px] font-medium text-black">
          Seu nome
        </label>
        <input
          id={id}
          type="text"
          autoComplete="name"
          autoFocus={!compact}
          required
          maxLength={MAX_LENGTH}
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className="h-12 rounded-lg border border-input bg-background px-3 text-[16px] leading-[18px] text-foreground transition-shadow outline-none focus:border-ring focus:shadow-[0_0_0_3px_color-mix(in_oklab,var(--color-ring)_30%,transparent)] md:text-[15px]"
        />
        {hint && (
          <p id={`${id}-hint`} className="text-[13px] leading-5 text-muted-foreground">
            {hint}
          </p>
        )}
      </div>

      {mutation.isError && (
        <Alert title="Não conseguimos salvar o seu nome" body="Confira se o servidor está no ar e tente de novo." />
      )}

      <button
        type="submit"
        disabled={!trimmed || trimmed === initialName || mutation.isPending}
        className={cx(
          btn.primary,
          'h-12 rounded-lg text-base',
          compact && 'md:h-10 md:self-start md:rounded-md md:text-sm',
        )}
      >
        {submitLabel}
      </button>
    </form>
  )
}

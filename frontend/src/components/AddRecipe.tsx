import * as Dialog from '@radix-ui/react-dialog'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, Link2, LoaderCircle, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { Drawer } from 'vaul'
import { ApiError, api } from '../api/client'
import type { Recipe } from '../api/types'
import { useIsDesktop } from '../lib/useMediaQuery'
import { btn, cx } from './ui'

const ERRORS: Record<string, { title: string; body: string }> = {
  recipe_not_found: {
    title: 'Não encontramos uma receita nessa página',
    body: 'Confira se o link abre uma receita (com ingredientes e modo de preparo) e tente de novo.',
  },
  fetch_failed: {
    title: 'Não conseguimos abrir esse link',
    body: 'Verifique se o endereço está certo e se o site está no ar.',
  },
  invalid_url: {
    title: 'Esse link não parece válido',
    body: 'Cole o endereço completo da página, como https://site.com/receita.',
  },
  network: {
    title: 'Sem conexão com o servidor',
    body: 'Confira se a API está rodando e tente de novo.',
  },
}
const FALLBACK_ERROR = { title: 'Algo deu errado', body: 'Tente de novo em instantes.' }

const TITLE = 'Adicionar receita'
const DESCRIPTION = 'Cole o link da página da receita. Vamos buscar e salvar tudo para você.'

function normalizeUrl(value: string) {
  const v = value.trim()
  if (!v) return v
  return /^https?:\/\//i.test(v) ? v : `https://${v}`
}

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function AddRecipe({ open, onOpenChange }: Props) {
  const isDesktop = useIsDesktop()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [url, setUrl] = useState('')

  const mutation = useMutation<Recipe, ApiError, string>({
    mutationFn: (u) => api.createRecipe(u),
    onSuccess: (recipe) => {
      queryClient.setQueryData(['recipe', recipe.id], recipe)
      void queryClient.invalidateQueries({ queryKey: ['recipes'] })
      handleOpenChange(false)
      // The recipe page shows the "Receita salva" toast from this state
      navigate(`/receitas/${recipe.id}`, { state: { saved: true } })
    },
  })

  // Clears the form on close, ready for next time
  const handleOpenChange = (next: boolean) => {
    if (!next) {
      setUrl('')
      mutation.reset()
    }
    onOpenChange(next)
  }

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const u = normalizeUrl(url)
    if (!u || mutation.isPending) return
    mutation.mutate(u)
  }

  const form = (
    <AddRecipeForm
      url={url}
      onUrlChange={(v) => {
        setUrl(v)
        if (mutation.isError) mutation.reset()
      }}
      onSubmit={submit}
      onCancel={() => handleOpenChange(false)}
      pending={mutation.isPending}
      error={mutation.error}
      variant={isDesktop ? 'dialog' : 'drawer'}
    />
  )

  if (isDesktop) {
    return (
      <Dialog.Root open={open} onOpenChange={handleOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-scrim" />
          <Dialog.Content
            className="fixed top-1/2 left-1/2 z-50 flex w-[520px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 flex-col gap-6 rounded-[16px] bg-background p-8 shadow-[0_24px_64px_#1B1E1640] focus:outline-none"
            onInteractOutside={(e) => mutation.isPending && e.preventDefault()}
          >
            <div className="flex items-start justify-between gap-4">
              <div className="flex flex-col gap-[6px]">
                <Dialog.Title className="font-serif text-[30px] leading-[34px] font-semibold tracking-[-0.01em] text-black">
                  {TITLE}
                </Dialog.Title>
                <Dialog.Description className="text-[15px] leading-[22px] text-muted-foreground">
                  {DESCRIPTION}
                </Dialog.Description>
              </div>
              <Dialog.Close
                aria-label="Fechar"
                className="-m-1 rounded-sm p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <X size={18} />
              </Dialog.Close>
            </div>
            {form}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    )
  }

  return (
    <Drawer.Root open={open} onOpenChange={handleOpenChange} repositionInputs={false}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-40 bg-scrim" />
        <Drawer.Content className="fixed inset-x-0 bottom-0 z-50 flex flex-col gap-5 rounded-t-[20px] bg-background px-5 pt-3 pb-[max(40px,env(safe-area-inset-bottom))] focus:outline-none">
          <div className="flex justify-center">
            <div className="h-[5px] w-11 rounded-full bg-border" />
          </div>
          <div className="flex flex-col gap-[6px]">
            <Drawer.Title className="font-serif text-[26px] leading-[30px] font-semibold tracking-[-0.01em] text-black">
              {TITLE}
            </Drawer.Title>
            <Drawer.Description className="text-[15px] leading-[22px] text-muted-foreground">
              {DESCRIPTION}
            </Drawer.Description>
          </div>
          {form}
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

interface FormProps {
  url: string
  onUrlChange: (v: string) => void
  onSubmit: (e: React.FormEvent) => void
  onCancel: () => void
  pending: boolean
  error: ApiError | null
  variant: 'dialog' | 'drawer'
}

function AddRecipeForm({ url, onUrlChange, onSubmit, onCancel, pending, error, variant }: FormProps) {
  const inputId = useId()
  const errorId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const drawer = variant === 'drawer'
  const err = error ? (ERRORS[error.code] ?? FALLBACK_ERROR) : null

  useEffect(() => {
    if (error) inputRef.current?.focus()
  }, [error])

  return (
    <form onSubmit={onSubmit} className={cx('flex flex-col', drawer ? 'gap-5' : 'gap-6')}>
      <div className="flex flex-col gap-2">
        <label htmlFor={inputId} className="text-sm leading-[18px] font-medium text-black">
          Link da receita
        </label>
        <div
          className={cx(
            'flex shrink-0 items-center gap-2 border px-3 transition-shadow',
            drawer ? 'h-12 rounded-lg' : 'h-11 rounded-md',
            err
              ? 'border-destructive shadow-[0_0_0_3px_color-mix(in_oklab,var(--color-destructive)_18%,transparent)]'
              : 'border-input focus-within:border-ring focus-within:shadow-[0_0_0_3px_color-mix(in_oklab,var(--color-ring)_30%,transparent)]',
          )}
        >
          <Link2 size={16} className="shrink-0 text-muted-foreground" />
          <input
            ref={inputRef}
            id={inputId}
            type="text"
            inputMode="url"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            autoFocus
            required
            placeholder="https://www.tudogostoso.com.br/receita/…"
            value={url}
            onChange={(e) => onUrlChange(e.target.value)}
            disabled={pending}
            aria-invalid={!!err}
            aria-describedby={err ? errorId : undefined}
            className="min-w-0 flex-1 bg-transparent text-[16px] leading-[18px] text-foreground outline-none placeholder:text-muted-foreground/70 disabled:opacity-70 md:text-[15px]"
          />
        </div>
      </div>

      {pending && <PreviewSkeleton />}

      {err && (
        <div
          id={errorId}
          role="alert"
          className="flex gap-3 rounded-lg border border-destructive/30 bg-destructive-muted px-4 py-[14px]"
        >
          <CircleAlert size={18} className="mt-px shrink-0 text-destructive" />
          <div className="flex flex-1 flex-col gap-1">
            <p className="text-sm leading-[18px] font-semibold text-destructive">{err.title}</p>
            <p className="text-sm leading-5 text-foreground">{err.body}</p>
          </div>
        </div>
      )}

      {drawer ? (
        <div className="flex flex-col gap-2">
          <button type="submit" disabled={pending || !url.trim()} className={cx(btn.primary, 'h-12 rounded-lg text-base')}>
            <SubmitLabel pending={pending} error={!!err} />
          </button>
          <button type="button" onClick={onCancel} className="h-11 text-[15px] leading-[18px] font-medium text-black">
            Cancelar
          </button>
        </div>
      ) : (
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onCancel} className={cx(btn.outline, 'h-10')}>
            Cancelar
          </button>
          <button type="submit" disabled={pending || !url.trim()} className={cx(btn.primary, 'h-10')}>
            <SubmitLabel pending={pending} error={!!err} />
          </button>
        </div>
      )}
    </form>
  )
}

function SubmitLabel({ pending, error }: { pending: boolean; error: boolean }) {
  if (pending)
    return (
      <>
        <LoaderCircle size={16} className="animate-spin" />
        Lendo a receita…
      </>
    )
  return <>{error ? 'Tentar de novo' : 'Importar receita'}</>
}

function PreviewSkeleton() {
  return (
    <div aria-hidden className="flex items-center gap-3 rounded-lg border border-border p-3">
      <div className="skeleton size-14 shrink-0 rounded-md" />
      <div className="flex flex-1 flex-col gap-2">
        <div className="skeleton h-3.5 w-3/4 rounded" />
        <div className="skeleton h-3 w-1/2 rounded" />
      </div>
    </div>
  )
}

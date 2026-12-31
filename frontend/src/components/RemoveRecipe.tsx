import { useMutation, useQueryClient } from '@tanstack/react-query'
import { LoaderCircle, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, api } from '../api/client'
import type { Recipe } from '../api/types'
import { Alert } from './Alert'
import { Modal } from './Modal'
import { btn, cx } from './ui'

/** Takes the recipe out of the library, after a confirmation, and goes back to the library. */
export function RemoveRecipe({ recipe }: { recipe: Recipe }) {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const mutation = useMutation({
    mutationFn: () =>
      api.removeRecipe(recipe.id).catch((error: unknown) => {
        // Already removed, in another tab: same result
        if (!(error instanceof ApiError && error.code === 'not_found')) throw error
      }),
    onSuccess: () => {
      for (const key of ['recipes', 'categories', 'authors', 'sites'])
        void queryClient.invalidateQueries({ queryKey: [key] })
      // The library shows the "Receita removida" toast from this state
      navigate('/', { replace: true, state: { toast: { title: 'Receita removida', body: `${recipe.title} saiu da sua biblioteca.` } } })
      queryClient.removeQueries({ queryKey: ['recipe', recipe.id] })
    },
  })

  const handleOpenChange = (next: boolean) => {
    if (!next) mutation.reset()
    setOpen(next)
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex h-9 items-center justify-center gap-[6px] text-sm leading-[18px] font-medium text-foreground underline-offset-4 hover:underline md:self-start"
      >
        <Trash2 size={14} />
        Remover da biblioteca
      </button>
      <Modal
        open={open}
        onOpenChange={handleOpenChange}
        title="Remover esta receita?"
        description={`${recipe.title} sai da sua biblioteca. Para guardar de novo, adicione o mesmo link.`}
        busy={mutation.isPending}
      >
        {mutation.isError && (
          <Alert title="Não conseguimos remover a receita" body="Confira se o servidor está no ar e tente de novo." />
        )}
        <div className="flex flex-col-reverse gap-2 md:flex-row md:justify-end">
          <button
            type="button"
            onClick={() => handleOpenChange(false)}
            className="h-11 text-[15px] leading-[18px] font-medium text-black md:h-10 md:rounded-md md:border md:border-input md:px-4 md:text-sm md:hover:bg-muted"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className={cx(btn.destructive, 'h-12 md:h-10')}
          >
            {mutation.isPending && <LoaderCircle size={16} className="animate-spin" />}
            {mutation.isError ? 'Tentar de novo' : 'Remover'}
          </button>
        </div>
      </Modal>
    </>
  )
}

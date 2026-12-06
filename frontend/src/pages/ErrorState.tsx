import { Link } from 'react-router'
import { btn, cx } from '../components/ui'

interface Props {
  title: string
  body?: string
  onRetry?: () => void
  backHome?: boolean
}

export function ErrorState({ title, body = 'Confira se a API está rodando e tente de novo.', onRetry, backHome }: Props) {
  return (
    <div className="mx-auto flex max-w-md flex-col gap-4 px-5 pt-24 md:px-0">
      <h1 className="font-serif text-[28px] leading-8 font-semibold tracking-[-0.01em] text-black">{title}</h1>
      <p className="text-base leading-6 text-muted-foreground">{body}</p>
      <div className="flex gap-2 pt-2">
        {onRetry && (
          <button type="button" onClick={onRetry} className={cx(btn.primary, 'h-10')}>
            Tentar de novo
          </button>
        )}
        {backHome && (
          <Link to="/" className={cx(btn.outline, 'h-10')}>
            Voltar para a biblioteca
          </Link>
        )}
      </div>
    </div>
  )
}

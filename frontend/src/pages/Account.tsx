import { useMutation } from '@tanstack/react-query'
import { ChevronLeft } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import { Alert } from '../components/Alert'
import { Avatar } from '../components/Avatar'
import { NameForm } from '../components/NameForm'
import { Toast } from '../components/Toast'
import { btn, cx } from '../components/ui'
import { useMe } from '../lib/session'

export function Account() {
  const me = useMe()
  return (
    <div className="mx-auto max-w-6xl px-5 pb-24 md:px-8 xl:px-0">
      <Link
        to="/"
        className="flex items-center gap-[6px] pt-6 text-sm leading-[18px] font-medium text-muted-foreground md:hidden"
      >
        <ChevronLeft size={16} />
        Biblioteca
      </Link>
      <header className="flex flex-col gap-[6px] pt-6 pb-6 md:pt-14 md:pb-8">
        <p className="text-xs leading-4 font-medium tracking-wide text-muted-foreground uppercase">ReciPin</p>
        <h1 className="font-serif text-[40px] leading-[44px] font-semibold tracking-tight text-black md:text-[56px] md:leading-[60px]">
          Sua conta
        </h1>
      </header>
      <div className="md:w-[400px]">{me.login_enabled ? <LoggedIn /> : <LocalUser />}</div>
    </div>
  )
}

function LoggedIn() {
  const me = useMe()
  const logout = useMutation({
    mutationFn: api.logout,
    // A full reload, so nothing of this person stays in memory
    onSuccess: () => window.location.assign('/'),
  })
  return (
    <div className="flex flex-col gap-8">
      <div className="flex items-center gap-4">
        <Avatar size="lg" />
        <div className="flex min-w-0 flex-col gap-[2px]">
          {me.name && <p className="text-lg leading-6 font-semibold break-words text-black">{me.name}</p>}
          {me.email && <p className="text-[15px] leading-5 break-words text-muted-foreground">{me.email}</p>}
        </div>
      </div>
      {logout.isError && (
        <Alert title="Não conseguimos sair da sua conta" body="Confira se o servidor está no ar e tente de novo." />
      )}
      <button
        type="button"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        className={cx(btn.outline, 'h-12 rounded-lg text-base md:h-10 md:self-start md:rounded-md md:text-sm')}
      >
        Sair
      </button>
    </div>
  )
}

function LocalUser() {
  const me = useMe()
  const [saved, setSaved] = useState(false)
  const close = useCallback(() => setSaved(false), [])
  return (
    <>
      {saved && <Toast title="Nome salvo" body={`Vamos chamar você de ${me.name}.`} onClose={close} />}
      <NameForm
        initialName={me.name ?? ''}
        submitLabel="Salvar"
        hint="Este ReciPin não usa login. Quem abrir este endereço vê a mesma biblioteca."
        compact
        onSaved={() => setSaved(true)}
      />
    </>
  )
}

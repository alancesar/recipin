import { useSearchParams } from 'react-router'
import { LOGIN_URL } from '../api/client'
import { Alert } from '../components/Alert'
import { EntryLayout } from '../components/EntryLayout'
import { btn, cx } from '../components/ui'

export function Login({ expired }: { expired: boolean }) {
  const [params] = useSearchParams()
  // Set by the API when the login fails (`FAILED_LOGIN_PATH`)
  const failed = params.has('erro')
  return (
    <EntryLayout
      title="Entrar"
      body={
        expired
          ? 'Sua sessão terminou. Entre de novo para continuar.'
          : 'Use a sua conta para ver as receitas que você guardou.'
      }
    >
      <div className="flex flex-col gap-5">
        {failed && (
          <Alert
            title="Não conseguimos entrar"
            body="Tente de novo. Se continuar, fale com quem cuida deste servidor."
          />
        )}
        {/* Leaves the app for the identity provider, so it isn't a router link */}
        <a href={LOGIN_URL} className={cx(btn.primary, 'h-12 rounded-lg text-base')}>
          {failed ? 'Tentar de novo' : 'Entrar'}
        </a>
      </div>
    </EntryLayout>
  )
}

import { EntryLayout } from '../components/EntryLayout'
import { NameForm } from '../components/NameForm'

/** Onboarding of an app without login: names the single local user. */
export function Welcome() {
  return (
    <EntryLayout
      title="Boas-vindas"
      body="Aqui ficam as receitas que você quer guardar, de qualquer site. Como podemos chamar você?"
    >
      <NameForm submitLabel="Começar" />
    </EntryLayout>
  )
}

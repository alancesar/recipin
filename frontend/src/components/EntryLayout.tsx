import { Logo } from './Logo'

interface Props {
  title: string
  body: string
  children: React.ReactNode
}

/** Pages shown before the app itself: welcome and login. */
export function EntryLayout({ title, body, children }: Props) {
  return (
    <main className="flex min-h-dvh flex-col px-5 pt-14 pb-10 md:items-center md:justify-center md:py-10">
      <div className="flex flex-col gap-10 md:w-[400px]">
        <Logo />
        <div className="flex flex-col gap-3">
          <h1 className="font-serif text-[40px] leading-[44px] font-semibold tracking-tight text-black md:text-[56px] md:leading-[60px]">
            {title}
          </h1>
          <p className="text-base leading-6 text-muted-foreground">{body}</p>
        </div>
        {children}
      </div>
    </main>
  )
}

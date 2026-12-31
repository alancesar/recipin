import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { Drawer } from 'vaul'
import { useIsDesktop } from '../lib/useMediaQuery'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  /** Keeps a click outside from closing it on desktop, while a request runs. */
  busy?: boolean
  children: React.ReactNode
}

/** A dialog on desktop and a drawer on mobile, with the same content. */
export function Modal({ open, onOpenChange, title, description, busy, children }: Props) {
  const isDesktop = useIsDesktop()

  if (isDesktop) {
    return (
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-scrim" />
          <Dialog.Content
            className="fixed top-1/2 left-1/2 z-50 flex w-[520px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 flex-col gap-6 rounded-[16px] bg-background p-8 shadow-[0_24px_64px_#1B1E1640] focus:outline-none"
            onInteractOutside={(e) => busy && e.preventDefault()}
          >
            <div className="flex items-start justify-between gap-4">
              <div className="flex min-w-0 flex-col gap-[6px]">
                <Dialog.Title className="font-serif text-[30px] leading-[34px] font-semibold tracking-[-0.01em] text-black">
                  {title}
                </Dialog.Title>
                <Dialog.Description className="text-[15px] leading-[22px] text-muted-foreground">
                  {description}
                </Dialog.Description>
              </div>
              <Dialog.Close
                aria-label="Fechar"
                className="-m-1 rounded-sm p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <X size={18} />
              </Dialog.Close>
            </div>
            {children}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    )
  }

  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange} repositionInputs={false}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-40 bg-scrim" />
        <Drawer.Content className="fixed inset-x-0 bottom-0 z-50 flex flex-col gap-5 rounded-t-[20px] bg-background px-5 pt-3 pb-[max(40px,env(safe-area-inset-bottom))] focus:outline-none">
          <div className="flex justify-center">
            <div className="h-[5px] w-11 rounded-full bg-border" />
          </div>
          <div className="flex flex-col gap-[6px]">
            <Drawer.Title className="font-serif text-[26px] leading-[30px] font-semibold tracking-[-0.01em] text-black">
              {title}
            </Drawer.Title>
            <Drawer.Description className="text-[15px] leading-[22px] text-muted-foreground">
              {description}
            </Drawer.Description>
          </div>
          {children}
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

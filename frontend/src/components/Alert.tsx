import { CircleAlert } from 'lucide-react'

interface Props {
  id?: string
  title: string
  body: string
}

/** Error alert (Paper "Alert / destructive"). */
export function Alert({ id, title, body }: Props) {
  return (
    <div
      id={id}
      role="alert"
      className="flex gap-3 rounded-lg border border-destructive/30 bg-destructive-muted px-4 py-[14px]"
    >
      <CircleAlert size={18} className="mt-px shrink-0 text-destructive" />
      <div className="flex flex-1 flex-col gap-1">
        <p className="text-sm leading-[18px] font-semibold text-destructive">{title}</p>
        <p className="text-sm leading-5 text-foreground">{body}</p>
      </div>
    </div>
  )
}

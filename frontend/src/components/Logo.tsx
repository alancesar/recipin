import { Book } from 'lucide-react'
import { Link } from 'react-router'

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-[10px]">
      <span className="flex size-[30px] shrink-0 items-center justify-center rounded-md bg-primary">
        <Book size={16} color="#fff" strokeWidth={2} />
      </span>
      <span className="font-serif text-[22px] leading-lg font-semibold tracking-[-0.01em] text-black">
        Receitas
      </span>
    </Link>
  )
}

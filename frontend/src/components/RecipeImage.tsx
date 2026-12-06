import { useState } from 'react'
import { cx } from './ui'

// Gradientes usados como placeholder no design
const FALLBACKS = [
  'linear-gradient(160deg, #E39A4C 0%, #B9662A 55%, #6E3A1A 100%)',
  'linear-gradient(150deg, #D7C08A 0%, #8E6F33 100%)',
  'linear-gradient(150deg, #9DB06B 0%, #44572B 100%)',
  'linear-gradient(150deg, #C25B3E 0%, #6E2618 100%)',
]

interface Props {
  src: string | null
  seed: number
  className?: string
  children?: React.ReactNode
}

export function RecipeImage({ src, seed, className, children }: Props) {
  const [failed, setFailed] = useState(false)
  return (
    <div
      className={cx('relative shrink-0 overflow-hidden', className)}
      style={{ backgroundImage: FALLBACKS[seed % FALLBACKS.length] }}
    >
      {src && !failed && (
        <img
          src={src}
          alt=""
          loading="lazy"
          // Sites como a Receiteria recusam a imagem (403) quando o Referer é outro domínio
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
          className="absolute inset-0 size-full object-cover"
        />
      )}
      {children}
    </div>
  )
}

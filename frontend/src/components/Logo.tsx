import { Link } from 'react-router'

/** Chef's hat as a pushpin. Same simplified drawing as `public/favicon.svg`, for small sizes. */
function LogoMark() {
  return (
    <svg viewBox="0 0 512 512" aria-hidden="true" className="size-full fill-primary-foreground">
      <g transform="translate(142.91 -108.01) rotate(30) scale(1.03)">
        <path d="M172 292V226.6A66 66 0 1 1 180 98.4A84 84 0 0 1 332 98.4A66 66 0 1 1 340 226.6V292Z" />
        <path d="M148 324H364A16 16 0 0 1 380 340V364A16 16 0 0 1 364 380H276V452L256 490 236 452V380H148A16 16 0 0 1 132 364V340A16 16 0 0 1 148 324Z" />
      </g>
    </svg>
  )
}

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-[10px]">
      <span className="size-[30px] shrink-0 rounded-md bg-primary">
        <LogoMark />
      </span>
      <span className="font-serif text-[22px] leading-lg font-semibold tracking-[-0.01em] text-black">
        ReciPin
      </span>
    </Link>
  )
}

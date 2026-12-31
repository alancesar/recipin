import { UserRound } from 'lucide-react'
import { Link } from 'react-router'
import { useMe } from '../lib/session'
import { cx } from './ui'

/** The user's initial in a circle (Paper "Avatar"). */
export function Avatar({ size = 'md' }: { size?: 'md' | 'lg' }) {
  const me = useMe()
  const [initial] = (me.name || me.email || '').trim()
  return (
    <span
      aria-hidden
      className={cx(
        'flex shrink-0 items-center justify-center rounded-full bg-secondary font-semibold text-secondary-foreground uppercase',
        size === 'lg' ? 'size-14 text-[22px] leading-7' : 'size-9 text-sm leading-[18px]',
      )}
    >
      {initial ?? <UserRound size={size === 'lg' ? 24 : 16} />}
    </span>
  )
}

export function AccountLink({ className }: { className?: string }) {
  return (
    <Link to="/conta" aria-label="Sua conta" className={cx('shrink-0 rounded-full', className)}>
      <Avatar />
    </Link>
  )
}

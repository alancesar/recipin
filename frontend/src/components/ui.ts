// Button classes from the design system (Button / default, outline)
export const btn = {
  primary:
    'inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm leading-[18px] font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-primary/55',
  outline:
    'inline-flex items-center justify-center gap-[6px] rounded-md border border-input bg-background px-4 text-sm leading-[18px] font-medium text-foreground transition-colors hover:bg-muted',
}

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(' ')
}

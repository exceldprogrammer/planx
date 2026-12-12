// Small display helpers shared by screens.
export const goalColor = (i: number) => (i % 2 === 0 ? 'var(--accent)' : 'var(--goal2)')

export function clock(hhmm: string) {
  const [h, m] = hhmm.split(':').map(Number)
  const d = new Date()
  d.setHours(h, m, 0, 0)
  return d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
}

const DAY_NAMES: Record<string, string> = { mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri', sat: 'Sat', sun: 'Sun' }
export function dayList(days: string[]) {
  if (days.length === 7) return 'Every day'
  return days.map((d) => DAY_NAMES[d] ?? d).join(', ')
}

export function shortDate(iso: string) {
  const d = new Date(`${iso}T12:00:00`)
  const sameYear = d.getFullYear() === new Date().getFullYear()
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: sameYear ? undefined : 'numeric' })
}

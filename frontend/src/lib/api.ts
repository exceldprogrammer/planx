// One small wrapper for every call to the planx API. Cookies are sent automatically (same site).
export type User = { id: string; name: string; email: string; timezone: string; tier: 'free' | 'pro' }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(res.status, friendlyError(data?.detail))
  return data as T
}

// FastAPI returns validation errors as a list; turn them into one readable sentence.
function friendlyError(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    const d = detail[0] as { loc?: string[]; msg?: string }
    const field = d.loc?.[d.loc.length - 1]
    if (field === 'password') return 'Password must be at least 10 characters.'
    if (field === 'email') return 'Enter a valid email address.'
    if (field === 'name') return 'Enter your first name.'
    if (field === 'goal') return 'Describe your goal in a few words.'
    return d.msg ?? 'Something went wrong.'
  }
  return 'Something went wrong. Please try again.'
}

export type DailyTask = { title: string; minutes: number; days: string[]; time_of_day: string }
export type Phase = { name: string; focus: string; milestone: string; daily_tasks: DailyTask[] }
export type PlanDraft = { title: string; why: string; success_metric: string; phases: Phase[]; first_week_tip: string }
export type GoalInput = { goal: string; days_per_week: number; minutes_per_day: number; details: string }
export type Draft = { plan: PlanDraft; provider: string; start_date: string; end_date: string }

export type TodayTask = {
  id: string; title: string; minutes: number; time_of_day: string
  goal_id: string; goal_title: string; color: number; phase: string; done: boolean
}
export type Streak = {
  current: number; today_complete: boolean; restores_used: number; restores_limit: number
  restores_left: number; extra_restores: number; can_restore: boolean; missed_day: string | null; streak_if_restored: number
}
export type Today = {
  date: string; has_goals: boolean; tasks: TodayTask[]
  week: { date: string; has_tasks: boolean; kept: boolean }[]
  streak: Streak
}
export type Goal = {
  id: string; title: string; why: string; success_metric: string; color: number
  start_date: string; end_date: string; current_phase: number | null
  phases: { name: string; focus: string; milestone: string; start_date: string; end_date: string
    tasks: { title: string; minutes: number; days: string[]; time_of_day: string }[] }[]
}

export type AppConfig = { google: boolean; push_public_key: string | null; email: boolean; payments: boolean }
export type Billing = {
  enabled: boolean; plan: 'free' | 'pro'; pro_until: string | null; interval: string | null
  subscription_status: string | null; can_manage: boolean; extra_restores: number
  prices: { monthly: number; yearly: number; restores: number; restore_pack_size: number }
}
export type UserSettings = {
  reminder_morning: string; reminder_evening: string; email_reminders: boolean; timezone: string
  google_linked: boolean; calendar_connected: boolean; push_devices: boolean
}

export const api = {
  me: () => request<User>('GET', '/auth/me'),
  signup: (b: { name: string; email: string; password: string; timezone: string }) =>
    request<User>('POST', '/auth/signup', b),
  login: (b: { email: string; password: string }) => request<User>('POST', '/auth/login', b),
  logout: () => request<void>('POST', '/auth/logout'),
  forgot: (email: string) => request<{ ok: boolean }>('POST', '/auth/forgot', { email }),
  resetPassword: (token: string, password: string) => request<User>('POST', '/auth/reset', { token, password }),
  deleteAccount: () => request<void>('POST', '/auth/delete-account', { confirm: 'DELETE' }),
  draftGoal: (b: GoalInput) => request<Draft>('POST', '/goals/draft', b),
  saveGoal: (b: GoalInput & { plan: PlanDraft; provider: string }) => request<{ id: string }>('POST', '/goals', b),
  goals: () => request<{ goals: Goal[]; limit: number }>('GET', '/goals'),
  archiveGoal: (id: string) => request<void>('DELETE', `/goals/${id}`),
  today: () => request<Today>('GET', '/today'),
  toggleTask: (id: string) => request<Today>('POST', `/today/tasks/${id}/toggle`),
  restoreStreak: () => request<Today>('POST', '/streak/restore'),
  config: () => request<AppConfig>('GET', '/config'),
  settings: () => request<UserSettings>('GET', '/settings'),
  updateSettings: (b: Partial<Pick<UserSettings, 'reminder_morning' | 'reminder_evening' | 'email_reminders' | 'timezone'>>) =>
    request<UserSettings>('PATCH', '/settings', b),
  pushSubscribe: (sub: PushSubscriptionJSON) => request<{ ok: boolean }>('POST', '/push/subscribe', sub),
  pushUnsubscribe: (endpoint: string) => request<void>('POST', '/push/unsubscribe', { endpoint }),
  pushTest: () => request<{ sent: number }>('POST', '/push/test'),
  calendarSync: () => request<{ ok: boolean }>('POST', '/calendar/sync'),
  calendarDisconnect: () => request<void>('DELETE', '/calendar'),
  billing: () => request<Billing>('GET', '/billing'),
  checkout: (kind: 'monthly' | 'yearly' | 'restores') => request<{ url: string }>('POST', '/billing/checkout', { kind }),
  verifyPayment: (reference: string) =>
    request<{ result: string; status: string; plan: string; extra_restores: number }>('GET', `/billing/verify?reference=${encodeURIComponent(reference)}`),
  manageSubscription: () => request<{ url: string }>('POST', '/billing/manage'),
}

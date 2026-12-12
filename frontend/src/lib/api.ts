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
    return d.msg ?? 'Something went wrong.'
  }
  return 'Something went wrong. Please try again.'
}

export const api = {
  me: () => request<User>('GET', '/auth/me'),
  signup: (b: { name: string; email: string; password: string; timezone: string }) =>
    request<User>('POST', '/auth/signup', b),
  login: (b: { email: string; password: string }) => request<User>('POST', '/auth/login', b),
  logout: () => request<void>('POST', '/auth/logout'),
}

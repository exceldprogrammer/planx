import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { BackLink, Button, ErrorNote, Field, GoogleButton, OrDivider, Screen, Title } from '../components/ui'
import { useAppConfig } from '../lib/config'
import { ApiError, api } from '../lib/api'
import { useAuth } from '../lib/auth'

export default function SignUp() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const config = useAppConfig()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/today" replace />

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true)
    setError('')
    try {
      const u = await api.signup({
        name: String(f.get('name')),
        email: String(f.get('email')),
        password: String(f.get('password')),
        // The phone's own time zone, so "today" and streaks reset at the user's midnight.
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      })
      setUser(u)
      navigate('/today', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach planx. Check your connection.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Screen>
      <BackLink to="/" />
      <Title sub="It takes 30 seconds. Then tell planx your goals.">Create your account</Title>

      <form onSubmit={onSubmit} className="mt-7 flex flex-1 flex-col">
        <div className="flex flex-col gap-3.5">
          {config?.google && (
            <>
              <GoogleButton />
              <OrDivider />
            </>
          )}
          <Field id="name" name="name" label="Your first name" autoComplete="given-name" required maxLength={80} />
          <Field id="email" name="email" type="email" label="Email" placeholder="you@example.com" autoComplete="email" required />
          <Field id="password" name="password" type="password" label="Password" placeholder="At least 10 characters" autoComplete="new-password" required minLength={10} maxLength={128} />
          <ErrorNote>{error}</ErrorNote>
        </div>

        <div className="mt-auto flex flex-col gap-3.5 pt-8">
          <p className="flex items-center gap-2 text-xs text-muted">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="stroke-accent-text">
              <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
              <path d="M9 12l2 2 4-4" />
            </svg>
            Your password is securely hashed. We never sell your data.
          </p>
          <Button type="submit" disabled={busy}>
            {busy ? 'Creating account…' : 'Create account'}
          </Button>
          <p className="text-center text-sm text-muted">
            Already have an account?{' '}
            <Link to="/login" className="font-semibold text-accent-text">
              Log in
            </Link>
          </p>
        </div>
      </form>
    </Screen>
  )
}

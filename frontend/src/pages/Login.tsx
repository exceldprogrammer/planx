import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'
import { BackLink, Button, ErrorNote, Field, GoogleButton, OrDivider, Screen, Title } from '../components/ui'
import { useAppConfig } from '../lib/config'
import { ApiError, api } from '../lib/api'
import { useAuth } from '../lib/auth'

export default function Login() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const config = useAppConfig()
  const [params] = useSearchParams()
  const [error, setError] = useState(params.get('error') === 'google' ? 'Google sign-in didn\'t finish. Please try again.' : '')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/today" replace />

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true)
    setError('')
    try {
      setUser(await api.login({ email: String(f.get('email')), password: String(f.get('password')) }))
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
      <Title sub="Pick up where you left off. Your streak is waiting.">Welcome back</Title>

      <form onSubmit={onSubmit} className="mt-7 flex flex-1 flex-col">
        <div className="flex flex-col gap-3.5">
          {config?.google && (
            <>
              <GoogleButton />
              <OrDivider />
            </>
          )}
          <Field id="email" name="email" type="email" label="Email" placeholder="you@example.com" autoComplete="email" required />
          <Field id="password" name="password" type="password" label="Password" autoComplete="current-password" required maxLength={128} />
          {config?.email && (
            <Link to="/forgot" className="self-end text-sm font-semibold text-accent-text">
              Forgot password?
            </Link>
          )}
          <ErrorNote>{error}</ErrorNote>
        </div>

        <div className="mt-auto flex flex-col gap-3.5 pt-8">
          <Button type="submit" disabled={busy}>
            {busy ? 'Logging in…' : 'Log in'}
          </Button>
          <p className="text-center text-sm text-muted">
            New to planx?{' '}
            <Link to="/signup" className="font-semibold text-accent-text">
              Create an account
            </Link>
          </p>
        </div>
      </form>
    </Screen>
  )
}

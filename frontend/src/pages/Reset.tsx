import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Button, ErrorNote, Field, Screen, Title } from '../components/ui'
import { ApiError, api } from '../lib/api'
import { useAuth } from '../lib/auth'

export default function Reset() {
  const [params] = useSearchParams()
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const token = params.get('token') ?? ''

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setUser(await api.resetPassword(token, String(new FormData(e.currentTarget).get('password'))))
      navigate('/today', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach planx. Check your connection.')
      setBusy(false)
    }
  }

  return (
    <Screen>
      <Title sub="Choose a new password. You'll be logged out on your other devices.">Set a new password</Title>
      <form onSubmit={onSubmit} className="mt-7 flex flex-1 flex-col gap-3.5">
        <Field id="password" name="password" type="password" label="New password" placeholder="At least 10 characters"
          autoComplete="new-password" required minLength={10} maxLength={128} />
        <ErrorNote>{error}</ErrorNote>
        {error && <Link to="/forgot" className="text-sm font-semibold text-accent-text">Get a new link</Link>}
        <div className="mt-auto pt-8">
          <Button type="submit" disabled={busy || !token}>{busy ? 'Saving…' : 'Save new password'}</Button>
        </div>
      </form>
    </Screen>
  )
}

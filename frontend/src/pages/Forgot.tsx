import { useState, type FormEvent } from 'react'
import { BackLink, Button, ErrorNote, Field, Screen, Title } from '../components/ui'
import { ApiError, api } from '../lib/api'

export default function Forgot() {
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.forgot(String(new FormData(e.currentTarget).get('email')))
      setSent(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach planx. Check your connection.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Screen>
      <BackLink to="/login" />
      <Title sub="Enter your email and we'll send you a link to set a new password.">Forgot your password?</Title>
      {sent ? (
        <p className="mt-6 rounded-2xl border border-accent-line bg-accent-soft p-4 text-sm text-accent-text">
          If that email has a planx account, a reset link is on its way. It works for 1 hour. Check your spam folder too.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="mt-7 flex flex-1 flex-col gap-3.5">
          <Field id="email" name="email" type="email" label="Email" placeholder="you@example.com" autoComplete="email" required />
          <ErrorNote>{error}</ErrorNote>
          <div className="mt-auto pt-8">
            <Button type="submit" disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</Button>
          </div>
        </form>
      )}
    </Screen>
  )
}

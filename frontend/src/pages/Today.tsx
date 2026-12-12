// Placeholder home screen for step 1. Step 2 fills it with AI daily tasks, the streak ring and restores.
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Button, Screen, ThemeToggle } from '../components/ui'
import { useAuth } from '../lib/auth'
import { useTheme } from '../lib/useTheme'

export default function Today() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [theme, toggleTheme] = useTheme()
  const [today] = useState(() => new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }))

  return (
    <Screen>
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-muted">{today}</p>
          <h1 className="font-display text-[28px] font-bold tracking-[-0.03em]">Hi {user?.name}</h1>
        </div>
        <ThemeToggle theme={theme} onToggle={toggleTheme} />
      </div>

      <section className="mt-8 rounded-3xl border border-streak-line bg-streak-soft p-5">
        <p className="font-display text-4xl font-bold text-streak-text">0</p>
        <p className="text-sm text-text-2">day streak. Finish all of today's tasks to start it.</p>
      </section>

      <section className="mt-4 rounded-3xl border border-line bg-surface p-5">
        <h2 className="font-display text-lg font-semibold">Your goals</h2>
        <p className="mt-1 text-sm text-muted">Goal setup with AI arrives in the next step of the build.</p>
        <p className="mt-4 text-xs text-muted-2">
          Plan: <span className="font-semibold text-accent-text">{user?.tier === 'pro' ? 'Pro' : 'Free'}</span> · Time zone: {user?.timezone}
        </p>
      </section>

      <div className="mt-auto pt-8">
        <Button
          variant="ghost"
          onClick={async () => {
            await logout()
            navigate('/', { replace: true })
          }}
        >
          Log out
        </Button>
      </div>
    </Screen>
  )
}

import { useNavigate } from 'react-router'
import TabBar from '../components/TabBar'
import { Button, Screen, ThemeToggle } from '../components/ui'
import { useAuth } from '../lib/auth'
import { useTheme } from '../lib/useTheme'

export default function Settings() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [theme, toggleTheme] = useTheme()

  return (
    <Screen>
      <div className="flex flex-1 flex-col pb-20">
        <h1 className="font-display text-[28px] font-bold tracking-[-0.03em]">Settings</h1>
        <section className="mt-5 divide-y divide-line-soft rounded-3xl border border-line bg-surface">
          <div className="p-4">
            <p className="font-medium">{user?.name}</p>
            <p className="text-sm text-muted">{user?.email}</p>
          </div>
          <div className="flex items-center justify-between p-4">
            <span>Plan</span>
            <span className="font-semibold text-accent-text">{user?.tier === 'pro' ? 'Pro' : 'Free'}</span>
          </div>
          <div className="flex items-center justify-between p-4">
            <span>Time zone</span>
            <span className="text-sm text-muted">{user?.timezone}</span>
          </div>
          <div className="flex items-center justify-between p-4">
            <span>{theme === 'dark' ? 'Dark mode' : 'Light mode'}</span>
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
          </div>
        </section>
        <p className="mt-3 text-xs text-muted">Reminders and Google Calendar arrive in the next update.</p>
        <div className="mt-auto pt-8">
          <Button variant="ghost" onClick={async () => { await logout(); navigate('/', { replace: true }) }}>
            Log out
          </Button>
        </div>
      </div>
      <TabBar />
    </Screen>
  )
}

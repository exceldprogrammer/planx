import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import TabBar from '../components/TabBar'
import { Button, ErrorNote, GoogleButton, Screen, ThemeToggle } from '../components/ui'
import { ApiError, api, type UserSettings } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useAppConfig } from '../lib/config'
import { disablePush, enablePush, needsInstallForPush, pushSupported, thisDeviceSubscribed } from '../lib/push'
import { useTheme } from '../lib/useTheme'

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-5">
      <h2 className="mb-2 px-1 text-xs font-semibold tracking-[0.08em] text-muted uppercase">{title}</h2>
      <div className="divide-y divide-line-soft rounded-3xl border border-line bg-surface">{children}</div>
    </section>
  )
}

function Row({ children }: { children: ReactNode }) {
  return <div className="flex items-center justify-between gap-3 p-4">{children}</div>
}

function Switch({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className={`relative h-7 w-12 shrink-0 rounded-full transition disabled:opacity-50 ${on ? 'bg-accent' : 'bg-line-strong'}`}
    >
      <span className={`absolute top-1 size-5 rounded-full bg-white shadow transition-all ${on ? 'left-6' : 'left-1'}`} />
    </button>
  )
}

export default function Settings() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [theme, toggleTheme] = useTheme()
  const config = useAppConfig()
  const [s, setS] = useState<UserSettings | null>(null)
  const [deviceOn, setDeviceOn] = useState(false)
  const [note, setNote] = useState(
    params.get('calendar') === 'connected'
      ? 'Google Calendar connected. Your tasks will appear in a calendar called "planx" in a minute.'
      : params.get('calendar') === 'denied'
        ? 'Calendar permission wasn\'t given. Tap Connect again and tick the calendar box.'
        : '',
  )
  const [error, setError] = useState('')

  useEffect(() => {
    api.settings().then(setS)
    thisDeviceSubscribed().then(setDeviceOn)
  }, [])

  async function save(patch: Parameters<typeof api.updateSettings>[0]) {
    setError('')
    try {
      setS(await api.updateSettings(patch))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save.')
    }
  }

  async function togglePush(on: boolean) {
    setError('')
    setNote('')
    try {
      if (on) {
        const result = await enablePush(config!.push_public_key!)
        if (result === 'denied') {
          setError('Notifications are blocked. Allow them for planx in your phone or browser settings.')
          return
        }
        setDeviceOn(true)
        await api.pushTest()
        setNote('Notifications are on. We just sent a test.')
      } else {
        await disablePush()
        setDeviceOn(false)
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not change notifications on this device.')
    }
  }

  const pushAvailable = Boolean(config?.push_public_key) && pushSupported()

  return (
    <Screen>
      <div className="flex flex-1 flex-col pb-20">
        <h1 className="font-display text-[28px] font-bold tracking-[-0.03em]">Settings</h1>
        {note && <p className="mt-4 rounded-2xl border border-accent-line bg-accent-soft p-3 text-sm text-accent-text">{note}</p>}
        {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}

        <Card title="Reminders">
          <Row>
            <div>
              <p className="font-medium">Notifications on this device</p>
              <p className="text-xs text-muted">
                {!config?.push_public_key
                  ? 'Not set up on the server yet.'
                  : needsInstallForPush()
                    ? 'On iPhone, add planx to your Home Screen first (Share → Add to Home Screen).'
                    : !pushSupported()
                      ? 'This browser doesn\'t support notifications.'
                      : 'Morning plan and an evening nudge if tasks are left.'}
              </p>
            </div>
            <Switch on={deviceOn} onChange={togglePush} label="Notifications on this device" disabled={!pushAvailable || needsInstallForPush()} />
          </Row>
          <Row>
            <label htmlFor="morning" className="font-medium">Morning plan</label>
            <input id="morning" type="time" value={s?.reminder_morning ?? ''} onChange={(e) => save({ reminder_morning: e.target.value })}
              className="rounded-xl border border-line bg-surface-2 px-3 py-2 text-sm text-text" />
          </Row>
          <Row>
            <label htmlFor="evening" className="font-medium">Evening streak check</label>
            <input id="evening" type="time" value={s?.reminder_evening ?? ''} onChange={(e) => save({ reminder_evening: e.target.value })}
              className="rounded-xl border border-line bg-surface-2 px-3 py-2 text-sm text-text" />
          </Row>
          {config?.email && (
            <Row>
              <div>
                <p className="font-medium">Email me too</p>
                <p className="text-xs text-muted">Only the evening nudge, only if tasks are left.</p>
              </div>
              <Switch on={Boolean(s?.email_reminders)} onChange={(v) => save({ email_reminders: v })} label="Email reminders" />
            </Row>
          )}
        </Card>

        <Card title="Google Calendar">
          <div className="p-4">
            {s?.calendar_connected ? (
              <>
                <p className="font-medium">Connected ✓</p>
                <p className="mt-1 text-xs text-muted">Your tasks are in a calendar called "planx", with a reminder 10 minutes before each one.</p>
                <div className="mt-3 flex gap-2">
                  <button type="button" onClick={() => api.calendarSync().then(() => setNote('Syncing your calendar…'))}
                    className="rounded-xl border border-line px-3 py-2 text-sm font-semibold">Sync now</button>
                  <button type="button" onClick={() => api.calendarDisconnect().then(() => api.settings().then(setS))}
                    className="rounded-xl px-3 py-2 text-sm font-semibold text-muted">Disconnect</button>
                </div>
              </>
            ) : config?.google ? (
              <>
                <p className="mb-3 text-sm text-muted">See every planx task on your calendar. planx can only touch its own "planx" calendar, never your other events.</p>
                <GoogleButton intent="calendar" label="Connect Google Calendar" />
              </>
            ) : (
              <p className="text-sm text-muted">Google Calendar isn't set up on the server yet.</p>
            )}
          </div>
        </Card>

        <Card title="Account">
          <Row>
            <div>
              <p className="font-medium">{user?.name}</p>
              <p className="text-sm text-muted">{user?.email}</p>
            </div>
            <Link to="/upgrade" className="font-semibold text-accent-text">
              {user?.tier === 'pro' ? 'Pro' : 'Free · Upgrade'}
            </Link>
          </Row>
          <Row>
            <span>Time zone</span>
            <span className="text-sm text-muted">{s?.timezone ?? user?.timezone}</span>
          </Row>
          <Row>
            <span>{theme === 'dark' ? 'Dark mode' : 'Light mode'}</span>
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
          </Row>
        </Card>

        <div className="mt-auto pt-8">
          <Button variant="ghost" onClick={async () => { await logout(); navigate('/', { replace: true }) }}>
            Log out
          </Button>
          <button
            type="button"
            onClick={async () => {
              if (window.prompt('This deletes your account, goals and streak forever. Type DELETE to confirm.') !== 'DELETE') return
              await api.deleteAccount()
              window.location.assign('/')
            }}
            className="mt-4 w-full text-center text-xs font-semibold text-muted underline"
          >
            Delete my account
          </button>
        </div>
      </div>
      <TabBar />
    </Screen>
  )
}

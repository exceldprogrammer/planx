import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import TabBar from '../components/TabBar'
import { ErrorNote, Screen } from '../components/ui'
import { ApiError, api, type Today as TodayData } from '../lib/api'
import { useAuth } from '../lib/auth'
import { clock, goalColor, shortDate } from '../lib/format'

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

export default function Today() {
  const { user } = useAuth()
  const [data, setData] = useState<TodayData | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    api.today().then(setData).catch(() => setError('Could not load today. Pull to refresh or try again.'))
  }, [])

  async function run(key: string, fn: () => Promise<TodayData>) {
    setBusy(key)
    setError('')
    try {
      setData(await fn())
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Check your connection.')
    } finally {
      setBusy(null)
    }
  }

  if (!data) {
    return (
      <Screen>
        <ErrorNote>{error}</ErrorNote>
        <div className="mt-10 h-40 animate-pulse rounded-3xl bg-surface" aria-busy="true" />
      </Screen>
    )
  }

  const { streak, tasks } = data
  const doneCount = tasks.filter((t) => t.done).length
  const dateLabel = new Date(`${data.date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
  const streakMsg = !data.has_goals
    ? 'Set a goal to start your streak.'
    : streak.today_complete
      ? 'Today is done. See you tomorrow!'
      : tasks.length === 0
        ? 'Rest day. Your streak is safe.'
        : `Finish ${tasks.length - doneCount} more to keep it going.`

  return (
    <Screen>
      <div className="pb-20">
        <p className="text-sm text-muted">{dateLabel}</p>
        <h1 className="font-display text-[28px] font-bold tracking-[-0.03em]">
          {greeting()}, {user?.name}
        </h1>

        <section className="mt-6 rounded-3xl border border-streak-line bg-streak-soft p-5">
          <div className="flex items-end justify-between">
            <div>
              <p className="font-display text-5xl leading-none font-bold text-streak-text">{streak.current}</p>
              <p className="mt-1 text-sm font-medium text-text-2">day streak</p>
            </div>
            {data.has_goals && tasks.length > 0 && (
              <p className="font-display text-2xl font-bold text-text">
                {doneCount}/{tasks.length}
              </p>
            )}
          </div>
          <p className="mt-3 text-sm text-text-2">{streakMsg}</p>

          <div className="mt-4 flex justify-between">
            {data.week.map((d) => {
              const isToday = d.date === data.date
              return (
                <div key={d.date} className="flex flex-col items-center gap-1">
                  <span className="text-[11px] text-muted">
                    {new Date(`${d.date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'narrow' })}
                  </span>
                  <span
                    className={`flex size-8 items-center justify-center rounded-full text-xs font-semibold ${
                      d.kept ? 'bg-streak text-on-streak' : isToday ? 'border-2 border-streak' : 'bg-surface text-muted-2'
                    }`}
                  >
                    {new Date(`${d.date}T12:00:00`).getDate()}
                  </span>
                </div>
              )
            })}
          </div>

          {streak.can_restore && (
            <button
              type="button"
              disabled={busy === 'restore'}
              onClick={() => run('restore', api.restoreStreak)}
              className="mt-4 w-full rounded-2xl bg-streak px-4 py-3 text-sm font-semibold text-on-streak disabled:opacity-60"
            >
              You missed {shortDate(streak.missed_day!)}. Restore your {streak.streak_if_restored}-day streak
            </button>
          )}
          <p className="mt-3 text-xs text-muted">
            {streak.restores_left} restore{streak.restores_left === 1 ? '' : 's'} left
            {streak.restores_left === 0 && (
              <>
                {' · '}
                <Link to="/upgrade" className="font-semibold text-streak-text">Get more</Link>
              </>
            )}
          </p>
        </section>

        <div className="mt-4">
          <ErrorNote>{error}</ErrorNote>
        </div>

        {!data.has_goals ? (
          <section className="mt-4 rounded-3xl border border-line bg-surface p-6 text-center">
            <h2 className="font-display text-xl font-semibold">What do you want from this year?</h2>
            <p className="mt-2 text-sm text-muted">Tell planx your goal. AI turns it into small daily tasks.</p>
            <Link to="/goals/new" className="mt-5 flex h-12 items-center justify-center rounded-2xl bg-accent font-semibold text-on-accent">
              Set my first goal
            </Link>
          </section>
        ) : (
          <section className="mt-4">
            <h2 className="mb-3 font-display text-lg font-semibold">Today's tasks</h2>
            {tasks.length === 0 && <p className="rounded-2xl bg-surface p-4 text-sm text-muted">Nothing planned today. Enjoy the rest.</p>}
            <ul className="flex flex-col gap-2.5">
              {tasks.map((t) => (
                <li key={t.id}>
                  <button
                    type="button"
                    disabled={busy === t.id}
                    onClick={() => run(t.id, () => api.toggleTask(t.id))}
                    aria-pressed={t.done}
                    className="flex w-full items-center gap-3.5 rounded-2xl border border-line bg-surface p-4 text-left transition active:scale-[0.99]"
                  >
                    <span
                      className={`flex size-7 shrink-0 items-center justify-center rounded-full border-2 ${t.done ? 'border-accent bg-accent text-on-accent' : 'border-line-strong'}`}
                    >
                      {t.done && (
                        <svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <path d="M2.5 6.2l2.3 2.3L9.5 3.8" />
                        </svg>
                      )}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={`block font-medium ${t.done ? 'text-muted line-through' : 'text-text'}`}>{t.title}</span>
                      <span className="mt-0.5 flex items-center gap-1.5 text-xs text-muted">
                        <span className="size-2 rounded-full" style={{ background: goalColor(t.color) }} />
                        {clock(t.time_of_day)} · {t.minutes} min · {t.goal_title}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      <TabBar />
    </Screen>
  )
}

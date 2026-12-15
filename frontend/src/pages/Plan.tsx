import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import TabBar from '../components/TabBar'
import { Screen } from '../components/ui'
import { api, type Goal } from '../lib/api'
import { dayList, goalColor, shortDate } from '../lib/format'

export default function Plan() {
  const [goals, setGoals] = useState<Goal[] | null>(null)
  const [limit, setLimit] = useState(1)

  const load = () => api.goals().then((r) => { setGoals(r.goals); setLimit(r.limit) })
  useEffect(() => { load() }, [])

  async function archive(g: Goal) {
    if (!window.confirm(`Remove "${g.title}"? Its tasks will stop showing on Today.`)) return
    await api.archiveGoal(g.id)
    load()
  }

  return (
    <Screen>
      <div className="pb-20">
        <h1 className="font-display text-[28px] font-bold tracking-[-0.03em]">Your plan</h1>
        {goals === null && <div className="mt-6 h-40 animate-pulse rounded-3xl bg-surface" />}
        {goals?.length === 0 && <p className="mt-4 text-muted">No goals yet.</p>}
        {goals?.map((g) => (
          <section key={g.id} className="mt-5 rounded-3xl border border-line bg-surface p-5">
            <div className="flex items-start gap-3">
              <span className="mt-2 size-2.5 shrink-0 rounded-full" style={{ background: goalColor(g.color) }} />
              <div className="flex-1">
                <h2 className="font-display text-xl font-semibold">{g.title}</h2>
                <p className="text-sm text-muted">🎯 {g.success_metric}</p>
              </div>
            </div>
            <ol className="mt-4 flex flex-col gap-3">
              {g.phases.map((p, i) => (
                <li key={i} className={`rounded-2xl p-3 ${i === g.current_phase ? 'bg-accent-soft' : 'bg-surface-2'}`}>
                  <p className="text-sm font-semibold">
                    {p.name} · {shortDate(p.start_date)} to {shortDate(p.end_date)}
                    {i === g.current_phase && <span className="ml-2 text-xs text-accent-text">Now</span>}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">{p.milestone}</p>
                  <ul className="mt-2 text-xs text-text-2">
                    {p.tasks.map((t, j) => <li key={j}>• {t.title} ({dayList(t.days)})</li>)}
                  </ul>
                </li>
              ))}
            </ol>
            <button type="button" onClick={() => archive(g)} className="mt-4 text-xs font-semibold text-muted underline">
              Remove this goal
            </button>
          </section>
        ))}
        {goals && goals.length < limit && (
          <Link to="/goals/new" className="mt-5 flex h-12 items-center justify-center rounded-2xl bg-accent font-semibold text-on-accent">
            Add a goal
          </Link>
        )}
        {goals && goals.length >= limit && goals.length > 0 && (
          <Link to="/upgrade" className="mt-5 block rounded-2xl border border-accent-line bg-accent-soft p-4 text-sm text-accent-text">
            Want more goals? Pro gives you up to 20 goals and 5 streak restores a month. <span className="font-semibold">See Pro →</span>
          </Link>
        )}
      </div>
      <TabBar />
    </Screen>
  )
}

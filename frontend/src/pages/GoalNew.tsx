import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { BackLink, Button, ErrorNote, Screen, Title } from '../components/ui'
import { ApiError, api, type Draft, type GoalInput } from '../lib/api'
import { clock, dayList, shortDate } from '../lib/format'

const DAY_CHOICES = [3, 4, 5, 7]
const MINUTE_CHOICES = [15, 30, 45, 60]

function Chips({ label, options, value, onChange, unit }: {
  label: string; options: number[]; value: number; onChange: (n: number) => void; unit: (n: number) => string
}) {
  return (
    <fieldset>
      <legend className="mb-2 text-[13px] font-medium text-text-2">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => (
          <button
            key={o}
            type="button"
            onClick={() => onChange(o)}
            aria-pressed={value === o}
            className={`h-10 rounded-full border px-4 text-sm font-semibold transition ${
              value === o ? 'border-accent bg-accent-soft text-accent-text' : 'border-line bg-surface text-text-2'
            }`}
          >
            {unit(o)}
          </button>
        ))}
      </div>
    </fieldset>
  )
}

export default function GoalNew() {
  const navigate = useNavigate()
  const [input, setInput] = useState<GoalInput>({ goal: '', days_per_week: 4, minutes_per_day: 30, details: '' })
  const [draft, setDraft] = useState<Draft | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [year] = useState(() => {
    const now = new Date()
    return now.getMonth() >= 10 ? now.getFullYear() + 1 : now.getFullYear()
  })

  async function onDraft(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setDraft(await api.draftGoal(input))
      window.scrollTo(0, 0)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach planx. Check your connection.')
    } finally {
      setBusy(false)
    }
  }

  async function onSave() {
    if (!draft) return
    setBusy(true)
    setError('')
    try {
      await api.saveGoal({ ...input, plan: draft.plan, provider: draft.provider })
      navigate('/today', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save. Check your connection.')
      setBusy(false)
    }
  }

  if (draft) {
    const { plan } = draft
    return (
      <Screen>
        <button type="button" onClick={() => setDraft(null)} className="self-start text-sm font-semibold text-accent-text">
          ← Change my answers
        </button>
        <p className="mt-6 text-xs font-semibold tracking-[0.08em] text-muted uppercase">
          Your plan · {shortDate(draft.start_date)} to {shortDate(draft.end_date)}
        </p>
        <h1 className="mt-1 font-display text-[28px] leading-tight font-bold tracking-[-0.03em]">{plan.title}</h1>
        <p className="mt-2 text-sm text-muted">{plan.why}</p>
        <p className="mt-3 rounded-2xl bg-accent-soft p-3 text-sm text-accent-text">🎯 {plan.success_metric}</p>

        <ol className="mt-5 flex flex-col gap-3">
          {plan.phases.map((p, i) => (
            <li key={i} className="rounded-2xl border border-line bg-surface p-4">
              <p className="font-display font-semibold">
                Phase {i + 1} · {p.name}
              </p>
              <p className="mt-1 text-sm text-muted">{p.focus}</p>
              <ul className="mt-3 flex flex-col gap-2">
                {p.daily_tasks.map((t, j) => (
                  <li key={j} className="text-sm">
                    <span className="font-medium text-text">{t.title}</span>
                    <span className="block text-xs text-muted">
                      {dayList(t.days)} · {clock(t.time_of_day)} · {t.minutes} min
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-text-2">Milestone: {p.milestone}</p>
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-text-2">💡 {plan.first_week_tip}</p>

        <div className="mt-6 flex flex-col gap-3">
          <ErrorNote>{error}</ErrorNote>
          <Button onClick={onSave} disabled={busy}>
            {busy ? 'Saving…' : 'Looks good, build my plan'}
          </Button>
          <Button variant="ghost" onClick={onDraft} disabled={busy}>
            Try a different plan
          </Button>
          {draft.provider === 'offline' && (
            <p className="text-center text-xs text-muted">AI isn't connected yet, so this is a simple starter plan.</p>
          )}
        </div>
      </Screen>
    )
  }

  return (
    <Screen>
      <BackLink to="/today" />
      <Title sub="Dream big. planx will make it doable, one day at a time.">What do you want to achieve by December {year}?</Title>
      <form onSubmit={onDraft} className="mt-6 flex flex-1 flex-col gap-5">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="goal" className="text-[13px] font-medium text-text-2">Your goal</label>
          <textarea
            id="goal"
            required
            minLength={3}
            maxLength={300}
            rows={3}
            value={input.goal}
            onChange={(e) => setInput({ ...input, goal: e.target.value })}
            placeholder="Run a half marathon"
            className="rounded-[14px] border border-line bg-surface p-4 text-[15px] text-text outline-none placeholder:text-muted-2 focus:border-accent focus:ring-1 focus:ring-accent"
          />
        </div>
        <Chips label="How many days a week can you work on it?" options={DAY_CHOICES} value={input.days_per_week}
          onChange={(n) => setInput({ ...input, days_per_week: n })} unit={(n) => (n === 7 ? 'Every day' : `${n} days`)} />
        <Chips label="How much time per day?" options={MINUTE_CHOICES} value={input.minutes_per_day}
          onChange={(n) => setInput({ ...input, minutes_per_day: n })} unit={(n) => (n === 60 ? '1 hour' : `${n} min`)} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="details" className="text-[13px] font-medium text-text-2">Anything else? (optional)</label>
          <input
            id="details"
            maxLength={500}
            value={input.details}
            onChange={(e) => setInput({ ...input, details: e.target.value })}
            placeholder="e.g. I can only run in the mornings"
            className="h-[52px] rounded-[14px] border border-line bg-surface px-4 text-[15px] text-text outline-none placeholder:text-muted-2 focus:border-accent focus:ring-1 focus:ring-accent"
          />
        </div>
        <div className="mt-auto flex flex-col gap-3 pt-4">
          <ErrorNote>{error}</ErrorNote>
          <Button type="submit" disabled={busy}>
            {busy ? 'planx AI is planning your year…' : 'Draft my plan'}
          </Button>
        </div>
      </form>
    </Screen>
  )
}

import { useState } from 'react'
import { Link, Navigate } from 'react-router'
import { Screen } from '../components/ui'
import { useAuth } from '../lib/auth'

export default function Welcome() {
  const { user } = useAuth()
  // From November on, invite people to plan next year.
  const [nextYear] = useState(() => {
    const now = new Date()
    return now.getMonth() >= 10 ? now.getFullYear() + 1 : now.getFullYear()
  })
  if (user) return <Navigate to="/today" replace />

  return (
    <Screen>
      <div className="flex items-center gap-2.5">
        <span className="flex size-8 items-center justify-center rounded-[10px] bg-accent text-on-accent">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" aria-hidden="true">
            <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
          </svg>
        </span>
        <span className="font-display text-xl font-bold tracking-tight">planx</span>
      </div>

      <div className="relative mx-auto my-10 flex size-56 items-center justify-center">
        <svg width="224" height="224" viewBox="0 0 224 224" aria-hidden="true" className="absolute inset-0">
          <circle cx="112" cy="112" r="100" fill="none" strokeWidth="12" className="stroke-surface-2" />
          <circle cx="112" cy="112" r="100" fill="none" strokeWidth="12" strokeLinecap="round" strokeDasharray="628" strokeDashoffset="170" transform="rotate(-90 112 112)" className="stroke-accent" />
          <circle cx="112" cy="112" r="78" fill="none" strokeWidth="12" className="stroke-surface-2" />
          <circle cx="112" cy="112" r="78" fill="none" strokeWidth="12" strokeLinecap="round" strokeDasharray="490" strokeDashoffset="90" transform="rotate(-90 112 112)" className="stroke-goal2" />
        </svg>
        <div className="text-center">
          <div className="font-display text-5xl font-bold text-streak-text">47</div>
          <div className="text-sm text-muted">day streak</div>
        </div>
      </div>

      <h1 className="font-display text-[34px] leading-[1.1] font-bold tracking-[-0.03em]">Big goals, broken into&nbsp;today.</h1>
      <p className="mt-3 text-[15px] leading-normal text-muted">
        Tell planx what you want from {nextYear}. AI turns it into a daily plan, puts it on your calendar and keeps you on track.
      </p>

      <div className="mt-auto flex flex-col gap-3 pt-8">
        <Link to="/signup" className="flex h-14 items-center justify-center gap-2 rounded-2xl bg-accent text-base font-semibold text-on-accent hover:opacity-90">
          Get started
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M5 12h14M13 6l6 6-6 6" />
          </svg>
        </Link>
        <Link to="/login" className="flex h-14 items-center justify-center rounded-2xl border border-line bg-surface text-base font-semibold text-text hover:bg-surface-2">
          I already have an account
        </Link>
      </div>
    </Screen>
  )
}

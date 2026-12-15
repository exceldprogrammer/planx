import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { BackLink, Button, ErrorNote, Screen } from '../components/ui'
import { ApiError, api, type Billing } from '../lib/api'
import { useAuth } from '../lib/auth'

const naira = (n: number) => `₦${n.toLocaleString('en-NG')}`

const PERKS = [
  { t: 'Up to 20 goals at once', s: 'Free covers 1 goal' },
  { t: '5 streak restores a month', s: 'Free gets 1' },
  { t: 'More AI plans', s: '30 new plans a day, so you can try ideas freely' },
  { t: 'Support an independent app', s: 'You help keep planx running and growing' },
]

export default function Upgrade() {
  const { refresh } = useAuth()
  const [params, setParams] = useSearchParams()
  const [billing, setBilling] = useState<Billing | null>(null)
  const [choice, setChoice] = useState<'yearly' | 'monthly'>('yearly')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState(() => (params.get('reference') || params.get('trxref') ? 'Confirming your payment…' : ''))

  useEffect(() => {
    const reference = params.get('reference') || params.get('trxref')
    const load = () => api.billing().then(setBilling)
    if (!reference) {
      load()
      return
    }
    // Back from Paystack: confirm the payment with the server, then show the result.
    api
      .verifyPayment(reference)
      .then(async (r) => {
        setNote(r.status === 'success' ? 'Payment received. Thank you! 🎉' : 'The payment didn\'t go through. You haven\'t been charged.')
        await refresh()
      })
      .catch(() => setNote('We couldn\'t confirm the payment yet. If you were charged, it will show up within a few minutes.'))
      .finally(() => {
        setParams({}, { replace: true })
        load()
      })
  }, [params, refresh, setParams])

  async function buy(kind: 'monthly' | 'yearly' | 'restores') {
    setBusy(true)
    setError('')
    try {
      const { url } = await api.checkout(kind)
      window.location.assign(url) // Paystack's secure payment page
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not start the payment. Check your connection.')
      setBusy(false)
    }
  }

  async function manage() {
    try {
      window.location.assign((await api.manageSubscription()).url)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not open subscription settings.')
    }
  }

  const p = billing?.prices
  const isPro = billing?.plan === 'pro'
  const until = billing?.pro_until ? new Date(billing.pro_until).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) : ''

  return (
    <Screen>
      <BackLink to="/settings" />
      <p className="mt-6 text-xs font-bold tracking-[0.12em] text-accent-text">PLANX PRO</p>
      <h1 className="mt-1 font-display text-[32px] leading-[1.1] font-bold tracking-[-0.03em]">Go further with every goal</h1>

      {note && <p className="mt-4 rounded-2xl border border-accent-line bg-accent-soft p-3 text-sm text-accent-text">{note}</p>}

      <ul className="mt-5 flex flex-col gap-3">
        {PERKS.map((x) => (
          <li key={x.t} className="flex gap-3">
            <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-text">✓</span>
            <span>
              <span className="block font-semibold">{x.t}</span>
              <span className="text-sm text-muted">{x.s}</span>
            </span>
          </li>
        ))}
      </ul>

      {!billing ? (
        <div className="mt-6 h-40 animate-pulse rounded-3xl bg-surface" />
      ) : !billing.enabled ? (
        <p className="mt-6 rounded-2xl bg-surface p-4 text-sm text-muted">Pro is coming very soon.</p>
      ) : isPro ? (
        <section className="mt-6 rounded-3xl border border-accent-line bg-accent-soft p-5">
          <p className="font-display text-lg font-semibold text-accent-text">You're on Pro 🎉</p>
          <p className="mt-1 text-sm text-text-2">
            {billing.subscription_status === 'non-renewing' || billing.subscription_status === 'cancelled'
              ? `Pro ends on ${until}.`
              : until ? `Renews around ${until}.` : 'Thanks for supporting planx.'}
          </p>
          {billing.can_manage && (
            <Button variant="ghost" onClick={manage}>Update card or cancel</Button>
          )}
        </section>
      ) : (
        <>
          <div className="mt-6 flex flex-col gap-2.5" role="radiogroup" aria-label="Choose a plan">
            {([
              ['yearly', 'Yearly', `${naira(Math.round(p!.yearly / 12))} a month, billed ${naira(p!.yearly)} a year`, naira(p!.yearly), Math.round((1 - p!.yearly / (p!.monthly * 12)) * 100)],
              ['monthly', 'Monthly', 'Cancel anytime', naira(p!.monthly), 0],
            ] as const).map(([key, name, sub, price, save]) => (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={choice === key}
                onClick={() => setChoice(key)}
                className={`flex items-center justify-between rounded-2xl border-2 p-4 text-left ${choice === key ? 'border-accent bg-accent-soft' : 'border-line bg-surface'}`}
              >
                <span>
                  <span className="flex items-center gap-2 font-semibold">
                    {name}
                    {save > 0 && <span className="rounded-full bg-streak px-2 py-0.5 text-[10px] font-bold text-on-streak">SAVE {save}%</span>}
                  </span>
                  <span className="text-xs text-muted">{sub}</span>
                </span>
                <span className="font-display text-lg font-bold">{price}</span>
              </button>
            ))}
          </div>
          <div className="mt-5 flex flex-col gap-3">
            <ErrorNote>{error}</ErrorNote>
            <Button onClick={() => buy(choice)} disabled={busy}>
              {busy ? 'Opening Paystack…' : choice === 'yearly' ? `Get Pro for ${naira(p!.yearly)} a year` : `Get Pro for ${naira(p!.monthly)} a month`}
            </Button>
            <p className="text-center text-xs text-muted">Secure payment by Paystack: card, bank transfer or USSD. Renews automatically, cancel anytime.</p>
          </div>
        </>
      )}

      {billing?.enabled && (
        <section className="mt-6 flex items-center justify-between rounded-2xl border border-line bg-surface p-4">
          <span>
            <span className="block font-semibold">Only need restores?</span>
            <span className="text-xs text-muted">
              {p!.restore_pack_size} for {naira(p!.restores)}, never expire{billing.extra_restores ? ` · you have ${billing.extra_restores}` : ''}
            </span>
          </span>
          <button type="button" disabled={busy} onClick={() => buy('restores')} className="rounded-xl bg-streak px-4 py-2 text-sm font-semibold text-on-streak disabled:opacity-60">
            Buy
          </button>
        </section>
      )}
      <div className="pb-8" />
    </Screen>
  )
}

import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Check, Copy, ExternalLink, KeyRound, ShieldCheck, Target, UserRound, Zap } from 'lucide-react'
import { useDevLogin, useMe, useStartChesscom, useVerifyChesscom } from '../api/hooks.js'
import { API_BASE } from '../api/client.js'
import { fmtDate } from '../lib/format.js'
import { HISTORY_DEFAULT } from '../lib/history.js'
import { HistoryOptions } from '../components/HistoryPicker.jsx'
import { Brand } from '../components/layout/AppShell.jsx'
import ThemePicker from '../components/layout/ThemePicker.jsx'
import ThemeToggle from '../components/layout/ThemeToggle.jsx'

const DEV_LOGIN = import.meta.env.VITE_DEV_LOGIN === '1'
const SETTINGS_URL = 'https://www.chess.com/settings'
const OAUTH_REQUEST_URL = 'https://forms.gle/RwGLuZkwDysCj2GV7'

export default function ConnectPage() {
  const navigate = useNavigate()
  const me = useMe()
  const start = useStartChesscom()
  const verify = useVerifyChesscom()
  const dev = useDevLogin()
  const [username, setUsername] = useState('')
  const [copied, setCopied] = useState(false)
  const [manualMode, setManualMode] = useState(true)
  const [maxGames, setMaxGames] = useState(HISTORY_DEFAULT)
  const challenge = start.data
  const trimmed = username.trim()
  const loggedIn = me.isSuccess

  const onStart = (e) => {
    e.preventDefault()
    if (!trimmed) return
    verify.reset()
    start.mutate(trimmed)
  }
  const onVerify = () => verify.mutate({ username: trimmed, maxGames }, { onSuccess: () => navigate('/', { replace: true }) })
  const onDev = () => trimmed && dev.mutate({ username: trimmed, maxGames }, { onSuccess: () => navigate('/', { replace: true }) })
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(challenge.code)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch { /* The code remains selectable if clipboard access is blocked. */ }
  }

  return (
    <main className="connect-page min-h-screen px-4 py-5 sm:px-8 sm:py-8">
      <div className="mx-auto max-w-6xl">
        <header className="flex items-center justify-between gap-3">
          <Brand />
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <ThemePicker placement="down" align="right" compact />
            {loggedIn && (
              <Link to="/" className="btn">
                <ArrowRight className="w-4 h-4" aria-hidden="true" /> Dashboard
              </Link>
            )}
          </div>
        </header>

        <div className="grid lg:grid-cols-[1fr_420px] gap-12 lg:gap-20 items-center pt-12 sm:pt-20 pb-14">
          <section className="max-w-2xl">
            <p className="eyebrow">Chess analytics for improving players</p>
            <h1 className="mt-5 text-[2.6rem] sm:text-[4rem] leading-[1.02] tracking-[-0.045em] font-semibold text-fg">
              Understand the moves behind your rating.
            </h1>
            <p className="mt-6 text-base sm:text-lg leading-7 text-fg2 max-w-xl">
              Connect your chess account to explore your patterns, review key moments, and build practice from your own games.
            </p>
            <dl className="mt-10 grid sm:grid-cols-3 gap-px rounded-xl overflow-hidden border border-line bg-line max-w-2xl">
              <Benefit icon={ShieldCheck} title="Private by design" detail="Public games only" />
              <Benefit icon={Zap} title="Made for progress" detail="Insights from your play" />
              <Benefit icon={Target} title="One clear view" detail="Every game in context" />
            </dl>
            <p className="mt-8 text-xs text-fg3">Independent project. ChessMetrics is not affiliated with Chess.com.</p>
          </section>

          <section className="surface-card p-6 sm:p-8 shadow-[0_30px_80px_-40px_rgb(0_0_0/0.35)]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="eyebrow">Get started</p>
                <h2 className="mt-2 text-2xl font-semibold tracking-tight">Connect Chess.com</h2>
                <p className="mt-2 text-sm leading-6 text-fg2">Link your account and import your public games.</p>
              </div>
              <span className="grid place-items-center w-10 h-10 rounded-xl bg-accent-soft text-accent shrink-0">
                <UserRound className="w-5 h-5" aria-hidden="true" />
              </span>
            </div>

            {manualMode ? (
              <>
                <form onSubmit={onStart} className="mt-7 space-y-2">
                  <label htmlFor="cc-username" className="label-uppercase">Chess.com username</label>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      id="cc-username"
                      className="input flex-1 min-w-0"
                      autoComplete="username"
                      autoCapitalize="none"
                      spellCheck={false}
                      placeholder="e.g. your_username"
                      value={username}
                      onChange={(e) => {
                        setUsername(e.target.value)
                        if (start.data) start.reset()
                      }}
                    />
                    <button type="submit" className="btn btn-accent !h-auto py-2.5" disabled={!trimmed || start.isPending}>
                      {start.isPending ? 'Loading…' : challenge ? 'New code' : 'Continue'} <ArrowRight className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </div>
                  {start.isError && <p role="alert" className="text-sm text-loss">{start.error.message}</p>}
                  <div className="pt-4">
                    <p id="history-label" className="label-uppercase mb-2">How many of your recent games should we analyse?</p>
                    <HistoryOptions value={maxGames} onChange={setMaxGames} />
                  </div>
                </form>

                {challenge ? (
                  <div className="mt-6 border-t border-line pt-6 space-y-5" aria-live="polite">
                    <div>
                      <p className="text-sm font-medium mb-2">Confirm it’s your profile</p>
                      <div className="flex items-center gap-2">
                        <code className="num flex-1 rounded-lg bg-inset border border-line py-3 text-center text-lg font-medium tracking-[.25em] select-all">
                          {challenge.code}
                        </code>
                        <button type="button" className="btn btn-icon !h-12 !w-12" onClick={copy} aria-label="Copy verification code">
                          {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                        </button>
                      </div>
                      {challenge.expires_at && (
                        <p className="mt-1.5 text-xs text-fg3">Expires {fmtDate(challenge.expires_at, { hour: '2-digit', minute: '2-digit' })}</p>
                      )}
                    </div>
                    <ol className="space-y-3 text-sm leading-5 text-fg2">
                      <li className="flex gap-3">
                        <Step n="1" />
                        <span>
                          Add the code to the <strong className="text-fg font-medium">Location</strong> field in{' '}
                          <a href={SETTINGS_URL} target="_blank" rel="noreferrer" className="text-accent underline underline-offset-2">
                            your Chess.com profile <ExternalLink className="inline w-3 h-3" aria-hidden="true" />
                          </a>
                          .
                        </span>
                      </li>
                      <li className="flex gap-3"><Step n="2" /> <span>Return here and verify your profile.</span></li>
                      <li className="flex gap-3"><Step n="3" /> <span>Remove the code when you’re done.</span></li>
                    </ol>
                    <button type="button" className="btn btn-accent w-full !h-10" onClick={onVerify} disabled={verify.isPending}>
                      {verify.isPending ? 'Checking profile…' : 'Verify and connect'}
                    </button>
                    {verify.isError && <p role="alert" className="text-sm text-loss">{verify.error.message}</p>}
                    {challenge.instructions && <p className="text-xs text-fg3">{challenge.instructions}</p>}
                  </div>
                ) : (
                  <div className="mt-5 flex gap-3 rounded-lg bg-inset border border-line p-4">
                    <ShieldCheck className="w-4 h-4 text-accent shrink-0 mt-0.5" aria-hidden="true" />
                    <div>
                      <p className="text-sm font-medium">We never ask for your password</p>
                      <p className="mt-1 text-xs leading-5 text-fg3">Ownership is verified with a temporary code on your public profile.</p>
                    </div>
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => setManualMode(false)}
                  className="mt-5 text-xs font-medium text-fg3 hover:text-fg underline underline-offset-4"
                >
                  About one-click OAuth
                </button>
              </>
            ) : (
              <div className="mt-6 space-y-4">
                <div className="flex gap-3 rounded-lg bg-inset border border-line p-4">
                  <ShieldCheck className="w-4 h-4 text-accent shrink-0 mt-0.5" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">OAuth setup is required once for ChessMetrics</p>
                    <p className="mt-1 text-xs leading-5 text-fg2">
                      Chess.com must approve this app and issue its OAuth credentials before users can connect with one click.
                      Until then, sign-in through Chess.com is unavailable.
                    </p>
                  </div>
                </div>
                <a className="btn btn-accent w-full !h-10" href={OAUTH_REQUEST_URL} target="_blank" rel="noreferrer">
                  Request OAuth access <ExternalLink className="w-4 h-4" aria-hidden="true" />
                </a>
                <button
                  type="button"
                  onClick={() => setManualMode(true)}
                  className="w-full text-xs font-medium text-fg3 hover:text-fg underline underline-offset-4"
                >
                  Use temporary profile-code verification instead
                </button>
              </div>
            )}

            <div className="mt-6 flex items-center gap-3 text-xs text-fg3">
              <span className="h-px flex-1 bg-line" />or<span className="h-px flex-1 bg-line" />
            </div>
            <a className="btn w-full mt-4 !h-10" href={`${API_BASE}/api/auth/lichess/login`}>
              <KeyRound className="w-4 h-4" aria-hidden="true" /> Connect Lichess
            </a>
            {DEV_LOGIN && (
              <div className="mt-5 border-t border-line pt-4">
                <p className="text-xs text-fg3 mb-2">Development only: skip ownership verification.</p>
                <button type="button" className="btn w-full" onClick={onDev} disabled={!trimmed || dev.isPending}>
                  {dev.isPending ? 'Logging in…' : 'Dev login'}
                </button>
                {dev.isError && <p role="alert" className="mt-2 text-sm text-loss">{dev.error.message}</p>}
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  )
}

function Benefit({ icon, title, detail }) {
  const Icon = icon
  return (
    <div className="bg-card p-4">
      <dt className="flex items-center gap-2 text-sm font-medium text-fg">
        <Icon className="w-4 h-4 text-accent" aria-hidden="true" />
        {title}
      </dt>
      <dd className="mt-1 text-xs text-fg3">{detail}</dd>
    </div>
  )
}

function Step({ n }) {
  return (
    <span aria-hidden="true" className="num w-5 h-5 shrink-0 grid place-items-center rounded-full border border-line text-[11px] text-fg2">
      {n}
    </span>
  )
}

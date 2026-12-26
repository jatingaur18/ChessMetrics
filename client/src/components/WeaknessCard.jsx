import { Link } from 'react-router-dom'
import { ArrowRight, ExternalLink } from 'lucide-react'
import { gameHref, num, pct } from '../lib/format.js'

export function DrillLink({ link, className = 'btn' }) {
  if (!link) return null
  if (link.external) {
    return (
      <a href={link.href} target="_blank" rel="noreferrer" className={className}>
        {link.label} <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
        <span className="sr-only">(opens in a new tab)</span>
      </a>
    )
  }
  return (
    <Link to={link.href} className={className}>
      {link.label} <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
    </Link>
  )
}

export default function WeaknessCard({ weakness: w, rank }) {
  const conf = typeof w.confidence === 'number' ? pct(w.confidence, 0) : w.confidence
  return (
    <article className="border border-line rounded-md p-3 bg-inset">
      <div className="flex items-start gap-3">
        {rank && (
          <span className="w-6 h-6 rounded-full bg-track text-fg text-xs font-semibold flex items-center justify-center shrink-0" aria-hidden="true">
            {rank}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold text-fg">{w.title}</h3>
          {w.description && <p className="text-xs text-fg2 mt-0.5">{w.description}</p>}
          <dl className="flex flex-wrap gap-x-4 gap-y-1 mt-2 text-[0.7rem] text-fg3">
            {w.frequency != null && (
              <div>
                <dt className="inline">Frequency </dt>
                <dd className="inline text-fg2">{num(w.frequency, 1)} / 100 games</dd>
              </div>
            )}
            {w.avgWinLost != null && (
              <div>
                <dt className="inline">Avg cost </dt>
                <dd className="inline text-fg2">{num(w.avgWinLost, 1)}% win chance</dd>
              </div>
            )}
            {w.sample != null && (
              <div>
                <dt className="inline">Sample </dt>
                <dd className="inline text-fg2">{num(w.sample)}</dd>
              </div>
            )}
            {conf && (
              <div>
                <dt className="inline">Confidence </dt>
                <dd className="inline text-fg2">{conf}</dd>
              </div>
            )}
          </dl>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <DrillLink link={w.drill} className="btn btn-accent text-xs py-1" />
            {w.examples.map((e, i) => (
              <Link key={`${e.gameId}-${i}`} to={gameHref(e.gameId, e.ply)} className="text-xs text-accent underline">
                Example {i + 1}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </article>
  )
}

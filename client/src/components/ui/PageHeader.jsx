import LiveBadge from './LiveBadge.jsx'

export default function PageHeader({ title, description, children, live = true }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 mb-8">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[1.65rem] sm:text-[2rem] leading-tight font-semibold tracking-[-0.03em] text-fg">{title}</h1>
          {live && <LiveBadge />}
        </div>
        {description && <p className="text-sm text-fg3 mt-1.5 max-w-2xl">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

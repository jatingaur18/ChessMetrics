export default function Panel({ title, subtitle, actions, children, className = '', bodyClassName = 'px-5 pb-5' }) {
  const hasHeader = title || subtitle || actions
  return (
    <section className={`surface-card min-w-0 overflow-hidden ${className}`}>
      {hasHeader && (
        <header className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 px-5 pt-4 pb-3">
          <div className="min-w-0">
            {title && <h2 className="panel-title">{title}</h2>}
            {subtitle && <p className="text-xs text-fg3 mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={hasHeader ? bodyClassName : bodyClassName.replace('px-5 pb-5', 'p-5')}>{children}</div>
    </section>
  )
}

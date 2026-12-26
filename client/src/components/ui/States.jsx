import { CircleX, Inbox, LoaderCircle } from 'lucide-react'

export function Loading({ label = 'Loading…', className = '' }) {
  return (
    <div role="status" className={`flex items-center justify-center gap-2 py-10 text-sm text-fg3 ${className}`}>
      <LoaderCircle className="w-4 h-4 animate-spin" aria-hidden="true" />
      {label}
    </div>
  )
}

export function ErrorState({ error, onRetry, className = '' }) {
  return (
    <div role="alert" className={`flex flex-col items-center gap-3 py-10 text-sm text-fg2 ${className}`}>
      <CircleX className="w-5 h-5 text-loss" aria-hidden="true" />
      <p>{error?.message || 'Something went wrong.'}</p>
      {onRetry && (
        <button type="button" className="btn" onClick={() => onRetry()}>
          Try again
        </button>
      )}
    </div>
  )
}

export function Empty({ title = 'Nothing here yet', children, className = '' }) {
  return (
    <div className={`flex flex-col items-center gap-2 py-10 text-center text-sm text-fg3 ${className}`}>
      <Inbox className="w-5 h-5" aria-hidden="true" />
      <p className="text-fg2 font-medium">{title}</p>
      {children && <div className="max-w-md">{children}</div>}
    </div>
  )
}

/** Render loading / error / empty for a React Query result, else children(data). */
export function QueryState({ query, isEmpty, empty, children }) {
  if (query.isPending) return <Loading />
  if (query.isError) return <ErrorState error={query.error} onRetry={query.refetch} />
  if (isEmpty?.(query.data)) return empty ?? <Empty />
  return children(query.data)
}

import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, FlipVertical2 } from 'lucide-react'

/** First / previous / next / last / flip buttons. */
export default function NavControls({ onFirst, onPrev, onNext, onLast, onFlip, flipped, atStart, atEnd, children }) {
  return (
    <div className="flex items-center justify-center gap-1.5" role="toolbar" aria-label="Move navigation">
      <button type="button" className="btn btn-icon" onClick={onFirst} disabled={atStart} aria-label="First move (Home)">
        <ChevronsLeft className="w-4 h-4" aria-hidden="true" />
      </button>
      <button type="button" className="btn btn-icon" onClick={onPrev} disabled={atStart} aria-label="Previous move (left arrow)">
        <ChevronLeft className="w-4 h-4" aria-hidden="true" />
      </button>
      {children}
      <button type="button" className="btn btn-icon" onClick={onNext} disabled={atEnd} aria-label="Next move (right arrow)">
        <ChevronRight className="w-4 h-4" aria-hidden="true" />
      </button>
      <button type="button" className="btn btn-icon" onClick={onLast} disabled={atEnd} aria-label="Last move (End)">
        <ChevronsRight className="w-4 h-4" aria-hidden="true" />
      </button>
      <button type="button" className="btn btn-icon" onClick={onFlip} aria-label="Flip board (f)" aria-pressed={flipped}>
        <FlipVertical2 className="w-4 h-4" aria-hidden="true" />
      </button>
    </div>
  )
}

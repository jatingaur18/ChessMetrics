import { useEffect, useRef } from 'react'

/** ← → Home End f Esc, ignored while typing in a field. Handlers read through a ref. */
export default function useNavKeys(handlers) {
  const ref = useRef(handlers)
  useEffect(() => {
    ref.current = handlers
  })
  useEffect(() => {
    const onKey = (e) => {
      const t = e.target
      if (t instanceof HTMLElement && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName))) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const h = ref.current
      const fn = { ArrowLeft: h.onPrev, ArrowRight: h.onNext, Home: h.onFirst, End: h.onLast, f: h.onFlip, Escape: h.onEscape }[e.key]
      if (!fn) return
      e.preventDefault()
      fn()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
}

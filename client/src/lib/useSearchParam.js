import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'

/** One URL search param as state. Changing any filter other than `page` resets `page`. */
export function useSearchParam(name, fallback = '') {
  const [sp, setSp] = useSearchParams()
  const value = sp.get(name) ?? fallback
  const set = useCallback(
    (val) => {
      setSp(
        (prev) => {
          const next = new URLSearchParams(prev)
          if (val === '' || val === null || val === undefined) next.delete(name)
          else next.set(name, String(val))
          if (name !== 'page') next.delete('page')
          return next
        },
        { replace: true },
      )
    },
    [name, setSp],
  )
  return [value, set]
}

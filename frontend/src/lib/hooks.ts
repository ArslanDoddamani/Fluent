import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorMessage } from './api'

/** Fetch JSON with loading/error state. Optional polling while `pollWhile(data)` is true. */
export function useApi<T = any>(url: string | null, opts: { pollWhile?: (d: T) => boolean; intervalMs?: number } = {}) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(!!url)
  const pollRef = useRef(opts.pollWhile)
  pollRef.current = opts.pollWhile

  const load = useCallback(async (quiet = false) => {
    if (!url) return
    if (!quiet) setLoading(true)
    try {
      const d = await api.get<T>(url)
      setData(d)
      setError(null)
      return d
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      if (!quiet) setLoading(false)
    }
  }, [url])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!data || !pollRef.current?.(data)) return
    const t = window.setTimeout(() => void load(true), opts.intervalMs ?? 2000)
    return () => window.clearTimeout(t)
  }, [data, load, opts.intervalMs])

  return { data, error, loading, reload: load, setData }
}

/** Wrap an async action with busy/error state. */
export function useAction<A extends unknown[], R>(fn: (...a: A) => Promise<R>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = useCallback(async (...a: A): Promise<R | undefined> => {
    setBusy(true)
    setError(null)
    try {
      return await fn(...a)
    } catch (e) {
      setError(errorMessage(e))
      return undefined
    } finally {
      setBusy(false)
    }
  }, [fn])
  return { run, busy, error, setError }
}

import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../lib/api'

export interface TaskProps {
  task: any
  /** Re-fetch the task from the server (quietly, without unmounting). */
  onChanged: () => Promise<unknown> | void
}

/**
 * Persisted in-progress UI state (never evidence of completion). Restored from task.state.ui,
 * saved debounced via POST /api/tasks/:id/state.
 */
export function usePersistedUi<T extends Record<string, unknown>>(task: any, initial: T) {
  const [ui, setUiRaw] = useState<T>(() => ({ ...initial, ...((task.state?.ui as Partial<T>) || {}) }))
  const timer = useRef<number | null>(null)
  const latest = useRef(ui)
  const id = task.id
  const flush = useCallback(() => {
    if (timer.current) {
      window.clearTimeout(timer.current)
      timer.current = null
      api.post(`/api/tasks/${id}/state`, { state: latest.current }).catch(() => {})
    }
  }, [id])
  const setUi = useCallback(
    (patch: Partial<T> | ((u: T) => Partial<T>)) => {
      setUiRaw((u) => {
        const next = { ...u, ...(typeof patch === 'function' ? patch(u) : patch) }
        latest.current = next
        if (timer.current) window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => {
          timer.current = null
          api.post(`/api/tasks/${id}/state`, { state: next }).catch(() => {})
        }, 600)
        return next
      })
    },
    [id],
  )
  useEffect(() => flush, [flush])
  return [ui, setUi] as const
}

export function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2 mt-5 text-sm font-semibold">{children}</h3>
}

export function BulletList({ items, tone }: { items?: string[]; tone?: 'good' | 'todo' }) {
  if (!items?.length) return null
  return (
    <ul className="space-y-1.5 text-sm">
      {items.map((s, i) => (
        <li key={i} className="flex gap-2">
          <span className={tone === 'good' ? 'text-emerald-500' : tone === 'todo' ? 'text-amber-500' : 'text-zinc-400'}>
            {tone === 'good' ? '✓' : tone === 'todo' ? '→' : '•'}
          </span>
          <span>{s}</span>
        </li>
      ))}
    </ul>
  )
}

/** Highlights letters of `a` that differ from `b` (simple position-aware diff via LCS). */
export function DiffWord({ value, against, tone }: { value: string; against: string; tone: 'bad' | 'good' }) {
  const a = value.toLowerCase()
  const b = against.toLowerCase()
  const m = a.length
  const n = b.length
  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0))
  for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
  const same = new Array(m).fill(false)
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      same[i] = true
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) i++
    else j++
  }
  const cls = tone === 'bad' ? 'bg-red-200 text-red-900 dark:bg-red-900/60 dark:text-red-100' : 'bg-emerald-200 text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-100'
  return (
    <span className="font-mono text-lg tracking-wide">
      {value.split('').map((ch, k) => (
        <span key={k} className={same[k] ? '' : `rounded px-0.5 ${cls}`}>
          {ch}
        </span>
      ))}
    </span>
  )
}

export function useDigitKeys(handler: (n: number) => void, enabled = true) {
  const h = useRef(handler)
  h.current = handler
  useEffect(() => {
    if (!enabled) return
    const f = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) return
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const n = parseInt(e.key, 10)
      if (n >= 1 && n <= 9) h.current(n - 1)
    }
    window.addEventListener('keydown', f)
    return () => window.removeEventListener('keydown', f)
  }, [enabled])
}

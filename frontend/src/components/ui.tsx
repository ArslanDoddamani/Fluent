import clsx from 'clsx'
import { AlertTriangle, CloudUpload, Info, Loader2, Volume2 } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { useState } from 'react'
import { speak } from '../lib/tts'

export { clsx }

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'
const variants: Record<Variant, string> = {
  primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-sm disabled:bg-brand-600/50',
  secondary:
    'bg-white text-zinc-800 border border-zinc-300 hover:bg-zinc-50 dark:bg-zinc-900 dark:text-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800',
  ghost: 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800',
  danger: 'bg-red-600 text-white hover:bg-red-700',
  success: 'bg-emerald-600 text-white hover:bg-emerald-700',
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md' | 'lg'; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60',
        size === 'sm' && 'px-3 py-1.5 text-sm',
        size === 'md' && 'px-4 py-2 text-sm',
        size === 'lg' && 'px-5 py-3 text-base',
        variants[variant],
        className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  )
}

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div {...rest} className={clsx('card p-5', className)}>
      {children}
    </div>
  )
}

const tones = {
  zinc: 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300',
  brand: 'bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300',
  green: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300',
  amber: 'bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  red: 'bg-red-50 text-red-700 dark:bg-red-900/30 dark:text-red-300',
  blue: 'bg-sky-50 text-sky-700 dark:bg-sky-900/30 dark:text-sky-300',
  violet: 'bg-violet-50 text-violet-700 dark:bg-violet-900/30 dark:text-violet-300',
}
export type Tone = keyof typeof tones

export function Badge({ tone = 'zinc', children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={clsx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium', tones[tone], className)}>
      {children}
    </span>
  )
}

/** Labels how a score/feedback was produced — never let transcript-only feedback look like audio analysis. */
export function BasisBadge({ basis }: { basis?: string | null }) {
  const map: Record<string, [Tone, string, string]> = {
    objective: ['green', 'Objective', 'Measured exactly (correct answers, recording duration, detected counts)'],
    audio: ['violet', 'Audio analysis', 'An AI model listened to your actual recording'],
    ai_estimate: ['blue', 'AI estimate', 'Rated by an AI model using a fixed rubric'],
    mixed: ['brand', 'Objective + AI', 'Combines measured data with an AI rubric rating'],
    transcript: ['amber', 'Transcript only', 'Based only on a text transcript — no audio-level analysis'],
    text: ['zinc', 'Text', 'Based on your typed text'],
    self_report: ['zinc', 'Self-report', 'Based on your own rating'],
    unavailable: ['zinc', 'Unavailable', 'Not enough evidence to score — no score was invented'],
  }
  const [tone, label, title] = map[basis || 'unavailable'] || map.unavailable
  return (
    <Badge tone={tone} title={title}>
      {label}
    </Badge>
  )
}

export function ExternalNote({ what = 'your text' }: { what?: string }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs text-zinc-500 dark:text-zinc-400" title="Data leaves your computer">
      <CloudUpload className="h-3.5 w-3.5" /> Sends {what} to your AI provider
    </span>
  )
}

export function Progress({ value, className, tone = 'brand' }: { value: number; className?: string; tone?: 'brand' | 'green' | 'amber' }) {
  const c = tone === 'green' ? 'bg-emerald-500' : tone === 'amber' ? 'bg-amber-500' : 'bg-brand-600'
  return (
    <div className={clsx('h-2 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800', className)} role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <div className={clsx('h-full rounded-full transition-all', c)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-zinc-500">
      <Loader2 className="h-4 w-4 animate-spin" /> {label}
    </div>
  )
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <Spinner label={label} />
    </div>
  )
}

export function ErrorBox({ error, onRetry, className }: { error: string | null | undefined; onRetry?: () => void; className?: string }) {
  if (!error) return null
  return (
    <div role="alert" className={clsx('flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200', className)}>
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1 whitespace-pre-wrap">{error}</div>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  )
}

export function InfoBox({ children, tone = 'blue', className }: { children: ReactNode; tone?: 'blue' | 'amber'; className?: string }) {
  return (
    <div className={clsx('flex items-start gap-3 rounded-xl border p-3 text-sm', tone === 'blue'
      ? 'border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-900 dark:bg-sky-950/40 dark:text-sky-200'
      : 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200', className)}>
      <Info className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{children}</div>
    </div>
  )
}

export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-300 p-10 text-center dark:border-zinc-700">
      {icon && <div className="mb-3 text-zinc-400">{icon}</div>}
      <div className="font-medium">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-zinc-500">{children}</div>}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <div className="mt-1 text-sm text-zinc-500 dark:text-zinc-400">{subtitle}</div>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Stat({ label, value, sub, icon }: { label: string; value: ReactNode; sub?: ReactNode; icon?: ReactNode }) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <div className="label">{label}</div>
        {icon && <div className="text-zinc-400">{icon}</div>}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value ?? '—'}</div>
      {sub && <div className="mt-1 text-xs text-zinc-500">{sub}</div>}
    </Card>
  )
}

export function scoreTone(s: number | null | undefined): Tone {
  if (s === null || s === undefined) return 'zinc'
  return s >= 75 ? 'green' : s >= 55 ? 'amber' : 'red'
}

export function ScoreRing({ value, size = 88, label }: { value: number | null | undefined; size?: number; label?: string }) {
  const r = size / 2 - 7
  const c = 2 * Math.PI * r
  const v = value ?? 0
  const color = value == null ? '#a1a1aa' : v >= 75 ? '#10b981' : v >= 55 ? '#f59e0b' : '#ef4444'
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="currentColor" className="text-zinc-200 dark:text-zinc-800" strokeWidth={7} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={7} fill="none" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c - (c * v) / 100} />
      </svg>
      <div className="absolute text-center">
        <div className="text-xl font-semibold tabular-nums">{value == null ? '—' : Math.round(v)}</div>
        {label && <div className="text-[10px] uppercase tracking-wide text-zinc-500">{label}</div>}
      </div>
    </div>
  )
}

export function SpeakButton({ text, rate, label, className }: { text: string; rate?: number; label?: string; className?: string }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  return (
    <button
      type="button"
      title={err || 'Listen'}
      aria-label={label ? `Listen: ${label}` : 'Listen'}
      onClick={async () => {
        setBusy(true)
        setErr(null)
        try {
          await speak(text, { rate })
        } catch (e) {
          setErr(e instanceof Error ? e.message : String(e))
        } finally {
          setBusy(false)
        }
      }}
      className={clsx('inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm text-brand-600 hover:bg-brand-50 dark:text-brand-300 dark:hover:bg-brand-900/30', err && 'text-red-600', className)}
    >
      {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Volume2 className="h-4 w-4" />}
      {label}
    </button>
  )
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-xl border border-zinc-200 bg-zinc-100 p-1 dark:border-zinc-800 dark:bg-zinc-900" role="tablist">
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={clsx('rounded-lg px-3 py-1.5 text-sm font-medium transition-colors', value === o.value ? 'bg-white shadow-sm dark:bg-zinc-800' : 'text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200')}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function ConfidencePicker({ value, onChange, label = 'How confident did you feel?' }: { value: number | null; onChange: (v: number) => void; label?: string }) {
  const labels = ['Very nervous', 'Nervous', 'Okay', 'Confident', 'Very confident']
  return (
    <div>
      <div className="mb-2 text-sm font-medium">{label}</div>
      <div className="flex flex-wrap gap-2">
        {labels.map((l, i) => (
          <button
            key={l}
            type="button"
            onClick={() => onChange(i + 1)}
            aria-pressed={value === i + 1}
            className={clsx('rounded-xl border px-3 py-1.5 text-sm', value === i + 1 ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200' : 'border-zinc-300 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800')}
          >
            {i + 1} · {l}
          </button>
        ))}
      </div>
    </div>
  )
}

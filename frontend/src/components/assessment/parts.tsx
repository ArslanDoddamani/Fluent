import { Check, Headphones, Mic, RotateCcw, Volume2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ConfidencePicker, Badge, Button, ErrorBox, InfoBox, clsx } from '../ui'
import { Recorder } from '../Recorder'
import type { RecordingResult } from '../../lib/audio'
import { errorMessage } from '../../lib/api'
import { decodeB64, playScript, speak, stopSpeaking } from '../../lib/tts'

const isTyping = (t: EventTarget | null) => t instanceof HTMLElement && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')

/** Multiple choice: click, or press 1–9 to pick and Enter to confirm. */
export function Mcq({ options, onSubmit, label = 'Continue' }: { options: string[]; onSubmit: (index: number) => Promise<void>; label?: string }) {
  const [sel, setSel] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function go(i = sel) {
    if (i === null || busy) return
    setBusy(true)
    setError(null)
    try {
      await onSubmit(i)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }
  const goRef = useRef(go)
  goRef.current = go

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (isTyping(e.target) || e.metaKey || e.ctrlKey || e.altKey) return
      const n = Number(e.key)
      if (n >= 1 && n <= options.length) setSel(n - 1)
      else if (e.key === 'Enter') {
        const b = document.activeElement
        if (b instanceof HTMLButtonElement && b.getAttribute('role') !== 'radio') return // focused action buttons handle Enter themselves
        void goRef.current()
      }
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [options.length])

  return (
    <div className="space-y-3">
      <div role="radiogroup" className="space-y-2">
        {options.map((o, i) => (
          <button
            key={i}
            type="button"
            role="radio"
            aria-checked={sel === i}
            onClick={() => setSel(i)}
            className={clsx(
              'flex w-full items-start gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-colors',
              sel === i ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30' : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800',
            )}
          >
            <span className={clsx('mt-px flex h-5 w-5 shrink-0 items-center justify-center rounded-md text-xs font-medium', sel === i ? 'bg-brand-600 text-white' : 'bg-zinc-100 text-zinc-500 dark:bg-zinc-800')}>{i + 1}</span>
            <span>{o}</span>
          </button>
        ))}
      </div>
      <ErrorBox error={error} />
      <div className="flex items-center gap-3">
        <Button onClick={() => void go()} disabled={sel === null} loading={busy}>{label}</Button>
        <span className="text-xs text-zinc-400">Press 1–{options.length} to choose, Enter to continue</span>
      </div>
    </div>
  )
}

/** Free-text answer. Enter submits (Shift+Enter = newline in multi-line mode). */
export function TextAnswer({ onSubmit, multiline, placeholder, label = 'Continue', minLength = 1 }: {
  onSubmit: (v: string) => Promise<void>; multiline?: boolean; placeholder?: string; label?: string; minLength?: number
}) {
  const [v, setV] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ref = useRef<HTMLInputElement & HTMLTextAreaElement>(null)
  useEffect(() => { ref.current?.focus() }, [])

  async function go() {
    if (v.trim().length < minLength || busy) return
    setBusy(true)
    setError(null)
    try {
      await onSubmit(v.trim())
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }
  const common = {
    ref,
    value: v,
    placeholder,
    spellCheck: false,
    autoComplete: 'off',
    autoCorrect: 'off',
    autoCapitalize: 'off',
    className: 'input',
    onChange: (e: React.ChangeEvent<HTMLInputElement & HTMLTextAreaElement>) => setV(e.target.value),
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' && !(multiline && e.shiftKey)) {
        e.preventDefault()
        void go()
      }
    },
  }
  return (
    <div className="space-y-3">
      {multiline ? <textarea {...common} rows={3} /> : <input {...common} type="text" />}
      <ErrorBox error={error} />
      <div className="flex items-center gap-3">
        <Button onClick={() => void go()} disabled={v.trim().length < minLength} loading={busy}>{label}</Button>
        <span className="text-xs text-zinc-400">Press Enter to continue{multiline ? ' (Shift+Enter for a new line)' : ''}</span>
      </div>
    </div>
  )
}

/** Plays a spelling word (sent as base64 so the word is never in plain text in the DOM). */
export function WordPlayer({ speakB64, label = 'Play the word' }: { speakB64: string; label?: string }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const play = async (rate = 1) => {
    setBusy(true)
    setErr(null)
    try {
      await speak(decodeB64(speakB64), { rate })
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => () => stopSpeaking(), [])
  return (
    <div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => void play(1)} loading={busy}><Volume2 className="h-4 w-4" /> {label}</Button>
        <Button variant="ghost" onClick={() => void play(0.7)} disabled={busy}>Slower</Button>
      </div>
      <ErrorBox className="mt-2" error={err} />
    </div>
  )
}

export const MAX_REPLAYS = 2

/** Listening clip player: 1 play + up to 2 replays; transcript is never shown here. */
export function ClipPlayer({ clip, plays, onPlay, compact }: { clip: any; plays: number; onPlay: () => void; compact?: boolean }) {
  const [playing, setPlaying] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const cancel = useRef<(() => void) | null>(null)
  useEffect(() => () => cancel.current?.(), [])
  const left = 1 + MAX_REPLAYS - plays

  async function play() {
    if (left <= 0 || playing) return
    onPlay()
    setPlaying(true)
    setErr(null)
    const p = playScript(clip.lines, clip.rate || 1)
    cancel.current = p.cancel
    try {
      await p.done
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setPlaying(false)
    }
  }
  return (
    <div className={clsx('rounded-xl border border-zinc-200 p-4 dark:border-zinc-800', playing && 'border-brand-400 bg-brand-50/50 dark:bg-brand-900/20')}>
      <div className="flex items-center gap-3">
        <Headphones className="h-5 w-5 text-brand-600" />
        <div className="flex-1 text-sm">
          {playing ? <b>Listening… focus on the audio.</b> : plays === 0 ? 'Press play and listen carefully. You can replay it twice.' : `${left} replay${left === 1 ? '' : 's'} left.`}
        </div>
        <Button size={compact ? 'sm' : 'md'} variant={plays === 0 ? 'primary' : 'secondary'} onClick={() => void play()} disabled={left <= 0 || playing}>
          {plays === 0 ? 'Play' : 'Replay'}
        </Button>
      </div>
      <ErrorBox className="mt-2" error={err} />
    </div>
  )
}

/** Record (and for self-confidence sections rate) one speaking item. */
export function RecordStep({ item, saved, processing, procError, needsConfidence, onUpload, onNext, nextLabel = 'Continue', hideTarget }: {
  item: any
  saved: boolean
  processing?: string | null
  procError?: string | null
  needsConfidence: boolean
  onUpload: (wav: Blob, confidence: number | null) => Promise<void>
  onNext: () => void
  nextLabel?: string
  hideTarget?: boolean
}) {
  const [captured, setCaptured] = useState<RecordingResult | null>(null)
  const [conf, setConf] = useState<number | null>(null)
  const [again, setAgain] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function upload(r: RecordingResult, c: number | null) {
    setBusy(true)
    setError(null)
    try {
      await onUpload(r.wav, c)
      setCaptured(null)
      setConf(null)
      setAgain(false)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (saved && !again) {
    return (
      <div className="space-y-3">
        <div className="flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-900/20 dark:text-emerald-200">
          <Check className="h-4 w-4" /> Saved — analysing in the background. Results appear in your report.
        </div>
        {processing === 'error' && procError && (
          <InfoBox tone="amber">
            Analysis hit a problem: {procError}. Don't worry — it will be retried automatically when you finish the assessment, and you can also retry it from the summary page.
          </InfoBox>
        )}
        <div className="flex flex-wrap gap-2">
          <Button onClick={onNext}>{nextLabel}</Button>
          <Button variant="secondary" onClick={() => setAgain(true)}><RotateCcw className="h-4 w-4" /> Record again</Button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {again && <InfoBox>Your new recording will replace the saved one.</InfoBox>}
      {needsConfidence && captured ? (
        <div className="space-y-4 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
          <audio controls src={captured.url} className="w-full" />
          <ConfidencePicker value={conf} onChange={setConf} label="How confident did you feel while answering?" />
          <ErrorBox error={error} />
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void upload(captured, conf)} disabled={conf === null} loading={busy}>Save answer</Button>
            <Button variant="secondary" onClick={() => { setCaptured(null); setConf(null) }} disabled={busy}><RotateCcw className="h-4 w-4" /> Record again</Button>
          </div>
        </div>
      ) : (
        <>
          <Recorder
            targetSeconds={hideTarget ? undefined : item.target_seconds}
            prepSeconds={item.prep_seconds || 0}
            submitLabel={needsConfidence ? 'Use this recording' : 'Save recording'}
            onSubmit={async (r) => {
              if (needsConfidence) setCaptured(r)
              else await onUpload(r.wav, null)
              if (!needsConfidence) setAgain(false)
            }}
          />
          {!needsConfidence && <ErrorBox error={error} />}
          {again && <Button variant="ghost" size="sm" onClick={() => setAgain(false)}>Keep my saved recording</Button>}
        </>
      )}
      <div className="flex items-center gap-1.5 text-xs text-zinc-400"><Mic className="h-3.5 w-3.5" /> No feedback is shown during the test.</div>
    </div>
  )
}

export function Chip({ active, children, onClick }: { active: boolean; children: React.ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={clsx('rounded-full border px-3.5 py-1.5 text-sm transition-colors', active ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200' : 'border-zinc-300 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800')}
    >
      {children}
    </button>
  )
}

export { Badge }

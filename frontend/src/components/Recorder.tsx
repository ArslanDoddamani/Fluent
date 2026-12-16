import { Mic, RotateCcw, Square, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { audioSupport, fmtTime, MicRecorder, type RecordingResult } from '../lib/audio'
import { Button, ErrorBox, clsx } from './ui'

/**
 * Microphone recorder: optional preparation countdown, live timer & level meter,
 * playback before submitting, re-record. Never interrupts the speaker.
 */
export function Recorder({
  onSubmit,
  targetSeconds,
  prepSeconds = 0,
  maxSeconds = 420,
  submitLabel = 'Submit recording',
  disabled,
  compact,
  autoSubmit,
}: {
  onSubmit: (r: RecordingResult) => Promise<void> | void
  targetSeconds?: number
  prepSeconds?: number
  maxSeconds?: number
  submitLabel?: string
  disabled?: boolean
  compact?: boolean
  autoSubmit?: boolean
}) {
  const [phase, setPhase] = useState<'idle' | 'prep' | 'recording' | 'processing' | 'review' | 'submitting'>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [prepLeft, setPrepLeft] = useState(prepSeconds)
  const [level, setLevel] = useState(0)
  const [result, setResult] = useState<RecordingResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const rec = useRef<MicRecorder | null>(null)
  const timer = useRef<number | null>(null)
  const support = audioSupport()

  useEffect(() => () => {
    rec.current?.cancel()
    if (timer.current) window.clearInterval(timer.current)
  }, [])

  const clear = () => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = null
  }

  async function begin() {
    setError(null)
    setResult(null)
    try {
      const r = new MicRecorder()
      await r.start()
      rec.current = r
      setPhase('recording')
      const t0 = Date.now()
      setElapsed(0)
      timer.current = window.setInterval(() => {
        const s = (Date.now() - t0) / 1000
        setElapsed(s)
        setLevel(r.level())
        if (s >= maxSeconds) void finish()
      }, 100)
    } catch (e) {
      setPhase('idle')
      setError(e instanceof Error && e.name === 'NotAllowedError'
        ? 'Microphone permission was denied. Allow microphone access for localhost in your browser settings.'
        : `Could not start recording: ${e instanceof Error ? e.message : e}`)
    }
  }

  function start() {
    if (prepSeconds > 0) {
      setPhase('prep')
      setPrepLeft(prepSeconds)
      const t0 = Date.now()
      timer.current = window.setInterval(() => {
        const left = prepSeconds - (Date.now() - t0) / 1000
        setPrepLeft(Math.max(0, left))
        if (left <= 0) {
          clear()
          void begin()
        }
      }, 200)
    } else void begin()
  }

  async function finish() {
    clear()
    if (!rec.current) return
    setPhase('processing')
    try {
      const r = await rec.current.stop()
      rec.current = null
      setResult(r)
      setPhase('review')
      if (autoSubmit) await submit(r)
    } catch (e) {
      setPhase('idle')
      setError(`Could not process the recording: ${e instanceof Error ? e.message : e}`)
    }
  }

  async function submit(r = result) {
    if (!r) return
    setPhase('submitting')
    setError(null)
    try {
      await onSubmit(r)
      setPhase('idle')
      setResult(null)
    } catch (e) {
      setPhase('review')
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  if (!support.ok) return <ErrorBox error={`Recording unavailable: ${support.reason}`} />

  const pct = targetSeconds ? Math.min(100, (elapsed / targetSeconds) * 100) : 0
  return (
    <div className={clsx('space-y-3', compact && 'space-y-2')}>
      {phase === 'prep' && (
        <div className="flex items-center gap-4 rounded-xl bg-brand-50 p-4 dark:bg-brand-900/30">
          <div className="text-3xl font-semibold tabular-nums text-brand-700 dark:text-brand-200">{Math.ceil(prepLeft)}</div>
          <div className="flex-1 text-sm">Preparation time — think about what you'll say. Recording starts automatically.</div>
          <Button size="sm" variant="secondary" onClick={() => { clear(); void begin() }}>Start now</Button>
        </div>
      )}
      {phase === 'recording' && (
        <div className="rounded-xl border border-red-200 bg-red-50/60 p-4 dark:border-red-900 dark:bg-red-950/30">
          <div className="flex items-center gap-4">
            <button onClick={finish} aria-label="Stop recording" className="recording-pulse flex h-12 w-12 items-center justify-center rounded-full bg-red-600 text-white">
              <Square className="h-5 w-5" fill="currentColor" />
            </button>
            <div className="flex-1">
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-semibold tabular-nums">{fmtTime(elapsed)}</span>
                {targetSeconds ? <span className="text-sm text-zinc-500">/ target {fmtTime(targetSeconds)}</span> : null}
              </div>
              <div className="mt-2 flex h-2 items-center gap-0.5" aria-hidden>
                {Array.from({ length: 24 }).map((_, i) => (
                  <div key={i} className={clsx('h-full flex-1 rounded-sm', i / 24 < level ? 'bg-red-500' : 'bg-red-200 dark:bg-red-900')} />
                ))}
              </div>
              {targetSeconds ? <div className="mt-2 h-1 overflow-hidden rounded bg-red-100 dark:bg-red-900"><div className="h-full bg-red-400" style={{ width: `${pct}%` }} /></div> : null}
            </div>
            <Button variant="secondary" size="sm" onClick={finish}>Stop</Button>
          </div>
          <div className="mt-2 text-xs text-zinc-500">Keep going — mistakes are fine. If you lose a word, pause silently and continue.</div>
        </div>
      )}
      {phase === 'processing' && <div className="text-sm text-zinc-500">Preparing audio…</div>}
      {(phase === 'review' || phase === 'submitting') && result && (
        <div className="space-y-3 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium">Your recording · {fmtTime(result.durationSeconds)}</span>
            {targetSeconds && result.durationSeconds < targetSeconds * 0.5 && (
              <span className="text-amber-600">Shorter than half the target — consider recording again.</span>
            )}
          </div>
          <audio controls src={result.url} className="w-full" />
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => submit()} loading={phase === 'submitting'}>
              <Upload className="h-4 w-4" /> {submitLabel}
            </Button>
            <Button variant="secondary" onClick={() => { setResult(null); setPhase('idle') }} disabled={phase === 'submitting'}>
              <RotateCcw className="h-4 w-4" /> Record again
            </Button>
          </div>
        </div>
      )}
      {phase === 'idle' && (
        <Button onClick={start} disabled={disabled} size={compact ? 'md' : 'lg'} className={compact ? '' : 'w-full sm:w-auto'}>
          <Mic className="h-4 w-4" /> {prepSeconds > 0 ? `Start (${prepSeconds}s preparation)` : 'Start recording'}
        </Button>
      )}
      <ErrorBox error={error} />
    </div>
  )
}

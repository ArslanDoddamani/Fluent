import { ArrowDown, ArrowRight, ArrowUp, Lightbulb } from 'lucide-react'
import type { ReactNode } from 'react'
import { recordingUrl } from '../lib/api'
import { Badge, BasisBadge, Card, InfoBox, clsx, scoreTone } from './ui'
import { BulletList, SectionTitle } from './tasks/shared'

const RUBRIC: [string, string][] = [
  ['fluency', 'Fluency'],
  ['grammar', 'Grammar'],
  ['vocabulary', 'Vocabulary'],
  ['sentence_formation', 'Sentence formation'],
  ['coherence', 'Coherence'],
]

/** Same tokenizer as backend/app/audio/analysis.py so filler_occurrences token indexes line up. */
const TOKEN_RE = /[A-Za-z]+(?:'[A-Za-z]+)?|[.,!?;:\-—…]/g

function HighlightedTranscript({ text, occurrences }: { text: string; occurrences: { index: number; token: string }[] }) {
  if (!occurrences?.length) return <>{text}</>
  const marked = new Set<number>()
  for (const o of occurrences) {
    marked.add(o.index)
    if (o.token === 'you know' || o.token === 'i mean') marked.add(o.index - 1) // two-word fillers
    if (o.token === 'repeated and') marked.add(o.index + 1)
  }
  const out: React.ReactNode[] = []
  let last = 0
  let i = 0
  for (const m of text.matchAll(TOKEN_RE)) {
    const start = m.index ?? 0
    if (marked.has(i) && /[A-Za-z]/.test(m[0])) {
      out.push(<span key={`t${i}`}>{text.slice(last, start)}</span>)
      out.push(<mark key={`m${i}`} className="rounded bg-amber-200 px-0.5 text-amber-950 dark:bg-amber-700/50 dark:text-amber-100">{m[0]}</mark>)
      last = start + m[0].length
    }
    i++
  }
  out.push(<span key="end">{text.slice(last)}</span>)
  return <>{out}</>
}

function Metric({ label, value, unit, prev, lowerBetter, fmt }: { label: string; value: number | null | undefined; unit?: string; prev?: number | null; lowerBetter?: boolean; fmt?: (n: number) => string }) {
  const f = fmt || ((n: number) => String(Math.round(n * 10) / 10))
  let delta: ReactNode = null
  if (value != null && prev != null && Math.abs(value - prev) >= 0.05 * Math.max(1, Math.abs(prev))) {
    const up = value > prev
    const good = lowerBetter === undefined ? null : lowerBetter ? !up : up
    delta = (
      <span className={clsx('ml-1 inline-flex items-center text-xs', good === null ? 'text-zinc-500' : good ? 'text-emerald-600' : 'text-red-600')} title={`Average of your recent sessions: ${f(prev)}`}>
        {up ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />}
        {f(Math.abs(value - prev))}
      </span>
    )
  }
  return (
    <div className="rounded-xl border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="mt-1 flex items-baseline text-lg font-semibold tabular-nums">
        {value == null ? '—' : f(value)}
        {value != null && unit && <span className="ml-1 text-xs font-normal text-zinc-500">{unit}</span>}
        {delta}
      </div>
    </div>
  )
}

/** Feedback panel for one speaking attempt (works for daily attempts and studio sessions). */
export function SpeakingFeedback({ attempt }: { attempt: any }) {
  const m = attempt.metrics || {}
  const prev = attempt.previous || {}
  const ev = attempt.evaluation
  const fillers: Record<string, number> = m.fillers || {}
  const fpm = m.fillers_per_minute
  const fmtDur = (n: number) => `${Math.floor(n / 60)}:${String(Math.round(n % 60)).padStart(2, '0')}`
  return (
    <div className="space-y-5">
      {attempt.recording_id != null && <audio controls src={recordingUrl(attempt.recording_id)} className="w-full" />}

      <div>
        <div className="mb-2 flex items-center justify-between">
          <div className="label">Transcript</div>
          {attempt.transcription_source && <span className="text-xs text-zinc-400">transcribed by {attempt.transcription_source}</span>}
        </div>
        <p className="rounded-xl bg-zinc-50 p-3 text-sm leading-relaxed dark:bg-zinc-950/50">
          {attempt.transcript ? <HighlightedTranscript text={attempt.transcript} occurrences={m.filler_occurrences || []} /> : <span className="text-zinc-500">No speech was transcribed.</span>}
        </p>
        {Object.keys(fillers).length > 0 && <div className="mt-1 text-xs text-zinc-500">Highlighted words are filler words.</div>}
      </div>

      <div>
        <div className="mb-2 flex items-center gap-2">
          <div className="label">Your numbers</div>
          <Badge tone="green" title="Computed from your recording and transcript — not estimated by AI">Measured</Badge>
          {prev.sessions ? <span className="text-xs text-zinc-400">arrows compare with your last {prev.sessions} sessions</span> : null}
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          <Metric label="Duration" value={m.duration_seconds} fmt={fmtDur} prev={prev.duration_seconds} />
          <Metric label="Words" value={m.word_count} />
          <Metric label="Speaking rate" value={m.speaking_rate_wpm} unit="wpm" prev={prev.speaking_rate_wpm} />
          <Metric label="Fillers" value={m.filler_count} lowerBetter />
          <Metric label="Fillers / min" value={fpm} prev={prev.fillers_per_minute} lowerBetter />
          <Metric label="Filler share" value={m.filler_percentage} unit="%" lowerBetter />
          <Metric label="Long pauses" value={m.long_pause_count} lowerBetter />
          <Metric label="Longest pause" value={m.longest_pause_seconds} unit="s" lowerBetter />
          <Metric label="Repetitions" value={Array.isArray(m.repetitions) ? m.repetitions.length : m.repetitions} lowerBetter />
          <Metric label="Pauses / min" value={m.pauses_per_minute} />
        </div>
        {Object.keys(fillers).length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-zinc-500">Filler breakdown:</span>
            {Object.entries(fillers)
              .sort((a, b) => b[1] - a[1])
              .map(([k, v]) => (
                <Badge key={k} tone="amber">
                  “{k}” × {v}
                </Badge>
              ))}
          </div>
        )}
        {fpm != null && fpm > 3 && (
          <InfoBox tone="amber" className="mt-3">
            <b>Replace fillers with pauses.</b> You used about {Math.round(fpm * 10) / 10} fillers a minute. When you feel an “um” coming, close your mouth and pause silently for a second — it sounds confident and gives you time to find the next phrase.
          </InfoBox>
        )}
      </div>


      {ev && (
        <Card className="space-y-1 border-brand-200 bg-brand-50/30 dark:border-brand-900 dark:bg-brand-900/10">
          <div className="flex flex-wrap items-center gap-2">
            <div className="label">AI evaluation</div>
            <BasisBadge basis="transcript" />
          </div>
          <p className="text-xs text-zinc-500">Based on the transcript — pronunciation is assessed separately in the Pronunciation studio.</p>
          <p className="pt-2 text-sm leading-relaxed">{ev.summary}</p>

          <div className="grid grid-cols-2 gap-2 pt-3 sm:grid-cols-5">
            {RUBRIC.map(([k, label]) => {
              const v = ev.scores?.[k]
              return (
                <div key={k} className="rounded-xl bg-white p-3 text-center dark:bg-zinc-900">
                  <Badge tone={scoreTone(v)}>{v == null ? 'n/a' : Math.round(v)}</Badge>
                  <div className="mt-1 text-xs text-zinc-500">{label}</div>
                </div>
              )
            })}
          </div>

          {ev.improved_sentences?.length > 0 && (
            <>
              <SectionTitle>Say it better</SectionTitle>
              <div className="space-y-3">
                {ev.improved_sentences.map((s: any, i: number) => (
                  <div key={i} className="rounded-xl bg-white p-4 dark:bg-zinc-900">
                    <div className="text-sm text-zinc-500 line-through decoration-zinc-300">{s.original}</div>
                    <div className="mt-1 flex items-start gap-2 text-base font-medium text-emerald-700 dark:text-emerald-300">
                      <ArrowRight className="mt-1 h-4 w-4 shrink-0" />
                      {s.improved}
                    </div>
                    {s.why && <div className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">{s.why}</div>}
                  </div>
                ))}
              </div>
            </>
          )}

          {ev.grammar_errors?.length > 0 && (
            <>
              <SectionTitle>Grammar to fix</SectionTitle>
              <div className="space-y-2">
                {ev.grammar_errors.map((g: any, i: number) => (
                  <div key={i} className="rounded-xl bg-white p-3 text-sm dark:bg-zinc-900">
                    <span className="text-red-600 line-through">{g.original}</span> <span className="text-zinc-400">→</span>{' '}
                    <span className="font-medium text-emerald-700 dark:text-emerald-300">{g.corrected}</span>
                    {g.category && <Badge className="ml-2">{g.category}</Badge>}
                    {g.explanation && <div className="mt-1 text-zinc-600 dark:text-zinc-400">{g.explanation}</div>}
                  </div>
                ))}
              </div>
            </>
          )}

          {ev.vocabulary_feedback?.length > 0 && (
            <>
              <SectionTitle>Vocabulary</SectionTitle>
              <ul className="space-y-1.5 text-sm">
                {ev.vocabulary_feedback.map((v: any, i: number) => (
                  <li key={i}>
                    Instead of <b>“{v.used}”</b> try <b className="text-emerald-700 dark:text-emerald-300">“{v.suggestion}”</b>
                    {v.why && <span className="text-zinc-500"> — {v.why}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}

          {(ev.repetition_notes || ev.hesitation_notes) && (
            <>
              <SectionTitle>Repetition and hesitation</SectionTitle>
              <div className="space-y-1 text-sm">
                {ev.repetition_notes && <p>{ev.repetition_notes}</p>}
                {ev.hesitation_notes && <p>{ev.hesitation_notes}</p>}
              </div>
            </>
          )}

          <div className="grid gap-4 pt-2 sm:grid-cols-2">
            {ev.strengths?.length > 0 && (
              <div>
                <SectionTitle>What went well</SectionTitle>
                <BulletList items={ev.strengths} tone="good" />
              </div>
            )}
            {ev.improvements?.length > 0 && (
              <div>
                <SectionTitle>Work on next</SectionTitle>
                <BulletList items={ev.improvements} tone="todo" />
              </div>
            )}
          </div>
          {ev.practice_recommendations?.length > 0 && (
            <>
              <SectionTitle>
                <span className="inline-flex items-center gap-1">
                  <Lightbulb className="h-4 w-4" /> Practice recommendations
                </span>
              </SectionTitle>
              <BulletList items={ev.practice_recommendations} />
            </>
          )}
        </Card>
      )}
    </div>
  )
}

import { AlertTriangle, Check, Circle, Loader2, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ClipPlayer, Mcq, RecordStep, TextAnswer, WordPlayer } from '../components/assessment/parts'
import { IntroForm } from '../components/assessment/IntroForm'
import { Badge, Button, Card, ErrorBox, InfoBox, Loading, Progress, clsx } from '../components/ui'
import { api } from '../lib/api'
import { useApp } from '../lib/app-context'
import { useAction, useApi } from '../lib/hooks'
import { stopSpeaking } from '../lib/tts'

type Step = { kind: 'item'; item: any } | { kind: 'listen'; clip: any } | { kind: 'question'; clip: any; q: any }
type Mode = { t: 'section'; section: string; idx: number } | { t: 'summary' }

const SPEECH = ['speaking', 'professional', 'pronunciation']
const rk = (section: string, key: string) => `${section}|${key}`

function stepsFor(section: string, items: any): Step[] {
  const list: any[] = items?.[section] || []
  if (section === 'listening')
    return list.flatMap((clip) => [{ kind: 'listen', clip } as Step, ...clip.questions.map((q: any) => ({ kind: 'question', clip, q }) as Step)])
  return list.map((item) => ({ kind: 'item', item }) as Step)
}
function stepKey(s: Step) {
  return s.kind === 'item' ? s.item.key : s.kind === 'listen' ? `listen:${s.clip.key}` : s.q.key
}
function answered(section: string, s: Step, responses: Record<string, any>): boolean {
  if (s.kind === 'listen') return s.clip.questions.some((q: any) => responses[rk(section, q.key)])
  const key = s.kind === 'item' ? s.item.key : s.q.key
  const r = responses[rk(section, key)]
  if (!r) return false
  return SPEECH.includes(section) ? r.recording_id != null : true
}
function firstOpenIdx(section: string, d: any): number {
  const steps = stepsFor(section, d.items)
  const i = steps.findIndex((s) => !answered(section, s, d.responses))
  return i === -1 ? steps.length : i
}
function nextMode(d: any): Mode {
  const sec = d.sections.find((s: any) => !s.completed)
  return sec ? { t: 'section', section: sec.key, idx: sec.key === 'intro' ? 0 : firstOpenIdx(sec.key, d) } : { t: 'summary' }
}

export default function AssessmentRunner() {
  const { id } = useParams()
  const nav = useNavigate()
  const { refresh } = useApp()
  const [mode, setMode] = useState<Mode | null>(null)
  const [plays, setPlays] = useState<Record<string, number>>({})
  const sawScoring = useRef(false)
  const { data, error, loading, reload, setData } = useApi<any>(`/api/assessments/${id}`, {
    pollWhile: (d) => d.status === 'scoring' || (mode?.t === 'summary' && Object.values(d.responses).some((r: any) => r.processing === 'processing')),
  })

  useEffect(() => {
    if (data && !mode && data.status === 'in_progress') setMode(nextMode(data))
  }, [data, mode])
  useEffect(() => {
    if (data?.status === 'scoring') sawScoring.current = true
    if (data?.status === 'completed') {
      if (data.kind === 'baseline') void refresh()
      nav(`/assessment/${id}/report`, { replace: true })
    }
  }, [data, id, nav, refresh])
  useEffect(() => () => stopSpeaking(), [])
  // scroll to top on each step
  useEffect(() => { window.scrollTo(0, 0) }, [mode])

  const finalize = useAction(async () => {
    const st = await api.post<any>(`/api/assessments/${id}/finalize`)
    sawScoring.current = true
    setData(st)
  })
  const retryProc = useAction(async () => {
    await api.post(`/api/assessments/${id}/retry-processing`)
    await reload(true)
  })

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorBox error={error} onRetry={() => void reload()} />
  if (!data) return null
  const exitTo = data.kind === 'baseline' ? '/welcome' : '/'

  if (data.status === 'completed') return <Loading label="Opening your report…" />

  if (data.status === 'scoring')
    return (
      <div className="mx-auto max-w-xl pt-16 text-center">
        <Loader2 className="mx-auto h-8 w-8 animate-spin text-brand-600" />
        <h1 className="mt-6 text-2xl font-semibold tracking-tight">Preparing your results</h1>
        <p className="mt-3 text-sm text-zinc-500">
          We're finishing the analysis of your recordings and scoring every skill. This usually takes a minute or two, sometimes a few. You can keep this page open — it will move on automatically.
        </p>
        <Progress className="mx-auto mt-6 max-w-xs" value={60} />
      </div>
    )

  const failedScoring = ((data.report?.error || data.error) || sawScoring.current) && data.status === 'in_progress' && !finalize.busy
  if (!mode) return <Loading />

  async function saveAnswer(section: string, key: string, response: Record<string, unknown>) {
    await api.post(`/api/assessments/${id}/answer`, { section, item_key: key, response })
    setData((d: any) => (d ? { ...d, responses: { ...d.responses, [rk(section, key)]: { response, recording_id: null, processing: null, error: null } } } : d))
  }
  async function upload(section: string, key: string, wav: Blob, conf: number | null) {
    const r = await api.upload<{ recording_id: number }>(`/api/assessments/${id}/record`, {
      section, item_key: key, self_confidence: conf === null ? undefined : String(conf), audio: wav,
    })
    setData((d: any) => (d ? { ...d, responses: { ...d.responses, [rk(section, key)]: { response: { self_confidence: conf }, recording_id: r.recording_id, processing: 'processing', error: null } } } : d))
  }
  const advance = () => setMode((m) => (m && m.t === 'section' ? { ...m, idx: m.idx + 1 } : m))
  const completeSection = async (section: string) => {
    const st = await api.post<any>(`/api/assessments/${id}/sections/${section}/complete`)
    setData(st)
    setMode(nextMode(st))
  }

  const current = mode.t === 'section' ? mode.section : null
  const sectionInfo = (data.sections as any[]).find((s) => s.key === current)

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5 flex items-center justify-between gap-3">
        <div className="text-sm font-medium text-zinc-500">
          {data.kind === 'baseline' ? 'Baseline assessment' : `Day ${data.scheduled_day} checkpoint`}
        </div>
        <Link to={exitTo} className="text-sm text-zinc-500 underline-offset-2 hover:underline" onClick={() => stopSpeaking()}>
          Save &amp; exit
        </Link>
      </div>

      <Stepper sections={data.sections} current={current} summary={mode.t === 'summary'} />

      {failedScoring && (
        <ErrorBox
          className="mb-4"
          error={`Scoring did not finish${(data.report?.error || data.error) ? `: ${data.report.error}` : '.'} Your answers are safe. You can try again.`}
          onRetry={() => void finalize.run()}
        />
      )}

      {mode.t === 'summary' ? (
        <Summary data={data} onFinalize={() => void finalize.run()} busy={finalize.busy} error={finalize.error} onRetryProc={() => void retryProc.run()} retrying={retryProc.busy} />
      ) : mode.section === 'intro' ? (
        <Card className="p-6">
          <h2 className="mb-1 text-lg font-semibold">About you</h2>
          <p className="mb-6 text-sm text-zinc-500">A few quick questions so your plan fits your life. Nothing here is scored.</p>
          <IntroForm
            onSubmit={async (body) => {
              const st = await api.post<any>(`/api/assessments/${id}/intro`, body)
              setData(st)
              setMode(nextMode(st))
            }}
          />
        </Card>
      ) : (
        <SectionView
          key={mode.section}
          section={mode.section}
          title={sectionInfo?.title || mode.section}
          data={data}
          idx={mode.idx}
          plays={plays}
          onPlay={(k) => setPlays((p) => ({ ...p, [k]: (p[k] || 0) + 1 }))}
          saveAnswer={saveAnswer}
          upload={upload}
          advance={advance}
          complete={() => completeSection(mode.section)}
        />
      )}
    </div>
  )
}

function Stepper({ sections, current, summary }: { sections: any[]; current: string | null; summary: boolean }) {
  return (
    <ol className="mb-6 flex flex-wrap gap-1.5" aria-label="Sections">
      {sections.map((s) => (
        <li
          key={s.key}
          aria-current={s.key === current ? 'step' : undefined}
          className={clsx(
            'flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium',
            s.key === current ? 'bg-brand-600 text-white' : s.completed ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300' : 'bg-zinc-100 text-zinc-500 dark:bg-zinc-800',
          )}
        >
          {s.completed ? <Check className="h-3 w-3" /> : <Circle className="h-3 w-3" />} {s.title}
        </li>
      ))}
      <li className={clsx('flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium', summary ? 'bg-brand-600 text-white' : 'bg-zinc-100 text-zinc-500 dark:bg-zinc-800')}>
        <Sparkles className="h-3 w-3" /> Results
      </li>
    </ol>
  )
}

function SectionView({ section, title, data, idx, plays, onPlay, saveAnswer, upload, advance, complete }: {
  section: string; title: string; data: any; idx: number; plays: Record<string, number>; onPlay: (k: string) => void
  saveAnswer: (s: string, k: string, r: Record<string, unknown>) => Promise<void>
  upload: (s: string, k: string, wav: Blob, c: number | null) => Promise<void>
  advance: () => void; complete: () => Promise<void>
}) {
  const steps = stepsFor(section, data.items)
  const questionSteps = steps.filter((s) => s.kind !== 'listen')
  const done = steps.length === 0 || idx >= steps.length
  const step = done ? null : steps[idx]
  const nDone = steps.slice(0, Math.min(idx, steps.length)).filter((s) => s.kind !== 'listen').length
  const pct = questionSteps.length ? (100 * nDone) / questionSteps.length : 100
  const { run, busy, error } = useAction(complete)
  const label = step?.kind === 'listen' ? `Clip` : `Item ${Math.min(nDone + 1, questionSteps.length)} of ${questionSteps.length}`

  if (done) {
    return (
      <Card className="p-6">
        <div className="flex items-center gap-2 text-emerald-600"><Check className="h-5 w-5" /> <span className="font-medium">{title}: all answered</span></div>
        <p className="mt-2 text-sm text-zinc-500">Your answers are saved. Correct answers and feedback appear in your report at the end.</p>
        {section === 'listening' && (
          <details className="mt-4 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
            <summary className="cursor-pointer font-medium">Show clip transcripts</summary>
            <div className="mt-3 space-y-4">
              {(data.items.listening || []).map((c: any) => (
                <div key={c.key}>
                  <div className="mb-1 font-medium">{c.title}</div>
                  {c.lines.map((l: any, i: number) => <div key={i} className="text-zinc-600 dark:text-zinc-300"><b>{l.speaker}:</b> {l.text}</div>)}
                </div>
              ))}
            </div>
          </details>
        )}
        <ErrorBox className="mt-4" error={error} />
        <Button className="mt-5" size="lg" onClick={() => void run()} loading={busy}>Continue</Button>
      </Card>
    )
  }

  const s = step!
  const k = stepKey(s)
  const nextBtn = idx + 1 >= steps.length ? 'Finish section' : 'Continue'
  return (
    <div>
      <div className="mb-3 flex items-center gap-3">
        <h2 className="text-sm font-semibold">{title}</h2>
        <Badge>{label}</Badge>
        <Progress className="flex-1" value={pct} />
      </div>
      <Card className="p-6" key={`${section}:${k}`}>
        {s.kind === 'listen' ? (
          <ListenIntro clip={s.clip} plays={plays[s.clip.key] || 0} onPlay={() => onPlay(s.clip.key)} onNext={advance} />
        ) : s.kind === 'question' ? (
          <div className="space-y-4">
            <ClipPlayer compact clip={s.clip} plays={plays[s.clip.key] || 0} onPlay={() => onPlay(s.clip.key)} />
            <div className="text-lg font-medium leading-snug">{s.q.question}</div>
            <Mcq options={s.q.options} label={nextBtn} onSubmit={async (i) => { await saveAnswer(section, s.q.key, { index: i }); advance() }} />
          </div>
        ) : (
          <ItemView
            section={section}
            item={s.item}
            response={data.responses[rk(section, s.item.key)]}
            nextLabel={nextBtn}
            saveAnswer={saveAnswer}
            upload={upload}
            advance={advance}
          />
        )}
      </Card>
    </div>
  )
}

function ListenIntro({ clip, plays, onPlay, onNext }: { clip: any; plays: number; onPlay: () => void; onNext: () => void }) {
  return (
    <div className="space-y-4">
      <div className="label">Listening clip</div>
      <h3 className="text-lg font-medium">{clip.title}</h3>
      <InfoBox>You'll hear a short conversation or talk, then answer {clip.questions.length} question{clip.questions.length === 1 ? '' : 's'}. The transcript is hidden until the section ends.</InfoBox>
      <ClipPlayer clip={clip} plays={plays} onPlay={onPlay} />
      <Button onClick={onNext} disabled={plays === 0}>Continue to questions</Button>
    </div>
  )
}

function ItemView({ section, item, response, nextLabel, saveAnswer, upload, advance }: {
  section: string; item: any; response: any; nextLabel: string
  saveAnswer: (s: string, k: string, r: Record<string, unknown>) => Promise<void>
  upload: (s: string, k: string, wav: Blob, c: number | null) => Promise<void>
  advance: () => void
}) {
  const saveText = async (v: string) => { await saveAnswer(section, item.key, { value: v }); advance() }
  const Prompt = ({ children }: { children: React.ReactNode }) => <div className="text-lg font-medium leading-snug">{children}</div>

  if (SPEECH.includes(section)) {
    const isReading = item.type === 'reading'
    return (
      <div className="space-y-4">
        <div className="label">{section === 'professional' ? 'Workplace scenario' : section === 'pronunciation' ? (isReading ? 'Read aloud' : 'Speak freely') : 'Speaking'}</div>
        <Prompt>{item.prompt}</Prompt>
        {isReading && <blockquote className="rounded-xl bg-zinc-50 p-4 text-base leading-relaxed dark:bg-zinc-800/60">{item.text}</blockquote>}
        <div className="text-xs text-zinc-500">
          {item.prep_seconds ? `${item.prep_seconds}s to prepare · ` : ''}aim for about {item.target_seconds}s.
        </div>
        <RecordStep
          item={item}
          saved={!!response && response.recording_id != null}
          processing={response?.processing}
          procError={response?.error}
          needsConfidence={section === 'speaking' || section === 'professional'}
          onUpload={(wav, c) => upload(section, item.key, wav, c)}
          onNext={advance}
          nextLabel={nextLabel}
        />
      </div>
    )
  }

  if (section === 'grammar')
    return (
      <div className="space-y-4">
        <div className="label">Grammar</div>
        <Prompt>{item.prompt}</Prompt>
        <Mcq options={item.options} label={nextLabel} onSubmit={async (i) => { await saveAnswer(section, item.key, { index: i }); advance() }} />
      </div>
    )

  if (section === 'vocabulary') {
    if (item.type === 'meaning' || item.type === 'context')
      return (
        <div className="space-y-4">
          <div className="label">{item.type === 'meaning' ? 'Meaning' : 'Choose the best word'}</div>
          <Prompt>{item.prompt}</Prompt>
          <Mcq options={item.options} label={nextLabel} onSubmit={async (i) => { await saveAnswer(section, item.key, { value: item.options[i] }); advance() }} />
        </div>
      )
    if (item.type === 'recall')
      return (
        <div className="space-y-4">
          <div className="label">Recall the word</div>
          <Prompt>{item.prompt}</Prompt>
          <div className="text-sm text-zinc-500">Hint: {item.hint}</div>
          <TextAnswer label={nextLabel} placeholder="Type the word" onSubmit={saveText} />
        </div>
      )
    return (
      <div className="space-y-4">
        <div className="label">Use it in a sentence</div>
        <Prompt>{item.prompt}</Prompt>
        <TextAnswer multiline label={nextLabel} placeholder="Write one natural sentence…" onSubmit={saveText} />
      </div>
    )
  }

  if (section === 'spelling') {
    const t = item.type
    return (
      <div className="space-y-4">
        <div className="label">Spelling</div>
        <Prompt>{item.prompt}</Prompt>
        {(t === 'listen' || t === 'sentence') && <WordPlayer speakB64={item.speak} />}
        {t === 'listen' && item.context && <div className="rounded-xl bg-zinc-50 p-3 text-sm italic dark:bg-zinc-800/60">“{item.context}”</div>}
        {t === 'meaning' && item.hint && <div className="text-sm text-zinc-500">Hint: {item.hint}</div>}
        {(t === 'missing' || t === 'correct') && <div className="rounded-xl bg-zinc-50 p-4 text-center font-mono text-2xl tracking-[0.3em] dark:bg-zinc-800/60">{item.display}</div>}
        <TextAnswer multiline={t === 'sentence'} label={nextLabel} placeholder={t === 'sentence' ? 'Write a sentence with the word…' : 'Type the word'} onSubmit={saveText} />
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2 text-sm text-amber-700">
      <AlertTriangle className="h-4 w-4" /> Unknown section type.
    </div>
  )
}

function Summary({ data, onFinalize, busy, error, onRetryProc, retrying }: {
  data: any; onFinalize: () => void; busy: boolean; error: string | null; onRetryProc: () => void; retrying: boolean
}) {
  const resp = Object.values(data.responses) as any[]
  const processing = resp.filter((r) => r.processing === 'processing').length
  const errors = resp.filter((r) => r.processing === 'error')
  return (
    <Card className="p-6">
      <h2 className="text-xl font-semibold tracking-tight">You've completed every section</h2>
      <p className="mt-2 text-sm text-zinc-500">Nice work. Next we'll score everything and build your personal report and 90-day plan.</p>
      <ul className="mt-4 space-y-1.5 text-sm">
        {(data.sections as any[]).map((s) => (
          <li key={s.key} className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-500" /> {s.title}</li>
        ))}
      </ul>
      {processing > 0 && (
        <div className="mt-4 flex items-center gap-2 text-sm text-zinc-500"><Loader2 className="h-4 w-4 animate-spin" /> {processing} recording{processing === 1 ? ' is' : 's are'} still being analysed. Scoring waits for them automatically.</div>
      )}
      {errors.length > 0 && (
        <InfoBox tone="amber" className="mt-4">
          <div>{errors.length} recording{errors.length === 1 ? '' : 's'} could not be analysed ({errors[0].error}). They will be retried; you can also retry now.</div>
          <Button size="sm" variant="secondary" className="mt-2" onClick={onRetryProc} loading={retrying}>Retry analysis</Button>
        </InfoBox>
      )}
      <ErrorBox className="mt-4" error={error} />
      <Button className="mt-6" size="lg" onClick={onFinalize} loading={busy}>Finish &amp; get my results</Button>
    </Card>
  )
}

import { CheckCircle2, Circle, Clock, Mic, ShieldCheck, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Recorder } from '../components/Recorder'
import { Badge, Button, Card, ErrorBox, ExternalNote, InfoBox, Loading, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { audioSupport } from '../lib/audio'
import { useApp } from '../lib/app-context'
import { useAction, useApi } from '../lib/hooks'
import { availableAccents, type Accent } from '../lib/tts'

interface Status {
  config: { api_key_set: boolean; base_url: string }
  database: { ok: boolean; path: string }
  capabilities: Record<string, { ok?: boolean; detail?: string } | any>
  capabilities_checked: boolean
  onboarding_completed: boolean
}
interface OnboardingState {
  baseline: { id: number; status: string; sections: { key: string; completed: boolean }[] } | null
  onboarding_completed: boolean
}

const CAPS: [string, string][] = [
  ['chat', 'Text AI (chat)'],
  ['audio_input', 'Audio understanding (audio input)'],
  ['transcription_endpoint', 'Transcription endpoint'],
  ['tts_endpoint', 'Text-to-speech endpoint'],
  ['local_whisper', 'Local Whisper (offline transcription)'],
]

function CheckRow({ ok, title, children, pending }: { ok: boolean | null; title: string; children?: React.ReactNode; pending?: boolean }) {
  return (
    <div className="flex items-start gap-3 py-3">
      <div className="mt-0.5">
        {pending ? <Circle className="h-5 w-5 text-zinc-300" /> : ok ? <CheckCircle2 className="h-5 w-5 text-emerald-500" /> : <XCircle className="h-5 w-5 text-red-500" />}
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">{title}</div>
        {children && <div className="mt-0.5 text-sm text-zinc-500 dark:text-zinc-400">{children}</div>}
      </div>
    </div>
  )
}

export default function Welcome() {
  const nav = useNavigate()
  const { refresh } = useApp()
  const status = useApi<Status>('/api/status')
  const onboarding = useApi<OnboardingState>('/api/onboarding/state')
  const [caps, setCaps] = useState<Record<string, any> | null>(null)
  const [accents, setAccents] = useState<Record<Accent, boolean> | null>(null)
  const [micTest, setMicTest] = useState(false)
  const support = audioSupport()

  useEffect(() => {
    void availableAccents().then(setAccents)
  }, [])
  useEffect(() => {
    if (onboarding.data?.onboarding_completed) nav('/', { replace: true })
  }, [onboarding.data, nav])
  useEffect(() => {
    if (status.data?.capabilities_checked) setCaps(status.data.capabilities)
  }, [status.data])

  const test = useAction(async () => {
    const r = await api.post<Record<string, any>>('/api/settings/test')
    setCaps(r)
    void refresh()
  })
  const start = useAction(async () => {
    const st = await api.post<{ id: number }>('/api/onboarding/start')
    nav(`/assessment/${st.id}`)
  })

  if (status.loading || onboarding.loading) return <Loading />
  if (status.error) return <ErrorBox error={status.error} onRetry={() => void status.reload()} />
  const s = status.data!
  const baseline = onboarding.data?.baseline
  const inProgress = !!baseline && baseline.status !== 'completed'
  const audioOk = caps?.audio_input?.ok

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Welcome to Fluent90" subtitle="A private 90-day English speaking coach that runs on your computer. Let's make sure everything works, then take your baseline assessment." />

      <Card className="mb-6 divide-y divide-zinc-100 dark:divide-zinc-800">
        <CheckRow ok={s.config.api_key_set} title="Configuration">
          {s.config.api_key_set ? (
            <>AI provider key is set ({s.config.base_url}).</>
          ) : (
            <>No API key yet. <Link to="/settings" className="font-medium text-brand-600 underline">Open Settings</Link> to add one — AI scoring and feedback need it.</>
          )}
        </CheckRow>
        <CheckRow ok={s.database.ok} title="Local database">
          {s.database.ok ? 'Ready. All your data stays on this computer.' : 'The database is not initialised. Check the backend logs.'}
        </CheckRow>
        <div>
          <CheckRow ok={!!caps && CAPS.every(([k]) => k === 'local_whisper' || k === 'tts_endpoint' || caps[k]?.ok)} pending={!caps} title="AI connectivity and audio capabilities">
            {!caps ? 'Not tested yet. Nothing about audio support is assumed — we check it for real.' : 'Test results below.'}
          </CheckRow>
          <div className="pb-4 pl-8">
            <Button variant="secondary" size="sm" onClick={() => void test.run()} loading={test.busy} disabled={!s.config.api_key_set}>
              Test AI capabilities
            </Button>
            {test.busy && <span className="ml-3 inline-block align-middle"><Spinner label="Testing (this can take ~30 seconds)…" /></span>}
            <ErrorBox className="mt-3" error={test.error} />
            {caps && (
              <ul className="mt-3 space-y-2">
                {CAPS.map(([k, label]) => {
                  const c = caps[k]
                  return (
                    <li key={k} className="flex items-start gap-2 text-sm">
                      {c?.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />}
                      <div>
                        <span className="font-medium">{label}</span> <Badge tone={c?.ok ? 'green' : 'red'}>{c?.ok ? 'ok' : 'failed'}</Badge>
                        {c?.detail && <div className="text-zinc-500">{c.detail}</div>}
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
            {caps && !audioOk && (
              <InfoBox tone="amber" className="mt-3">
                Audio understanding is not verified, so pronunciation cannot be analysed from your actual audio. Speaking will still work: recordings are transcribed and feedback on pronunciation will be clearly labelled <b>transcript only</b> — no pronunciation score is invented.
              </InfoBox>
            )}
          </div>
        </div>
        <div>
          <CheckRow ok={support.ok} title="Browser audio">
            {support.ok ? 'Microphone recording is supported.' : support.reason}
            {accents && (
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                <span className="text-xs">Voices for listening:</span>
                {(Object.keys(accents) as Accent[]).map((a) => (
                  <Badge key={a} tone={accents[a] ? 'green' : 'zinc'}>{a} {accents[a] ? 'available' : 'not installed'}</Badge>
                ))}
              </div>
            )}
          </CheckRow>
          {support.ok && (
            <div className="pb-4 pl-8">
              {micTest ? (
                <div className="space-y-2">
                  <Recorder compact submitLabel="Done" onSubmit={() => setMicTest(false)} />
                  <div className="text-xs text-zinc-500">Played back locally only — nothing is uploaded.</div>
                </div>
              ) : (
                <Button variant="secondary" size="sm" onClick={() => setMicTest(true)}>
                  <Mic className="h-4 w-4" /> Test my microphone
                </Button>
              )}
            </div>
          )}
        </div>
      </Card>

      <Card className="mb-6 space-y-3">
        <div className="flex items-center gap-2 font-medium"><Clock className="h-4 w-4 text-brand-600" /> Your baseline assessment</div>
        <p className="text-sm text-zinc-600 dark:text-zinc-300">
          It takes about 40–60 minutes: a short questionnaire, speaking, vocabulary, spelling, grammar, listening and pronunciation. You can pause and resume any time — every answer is saved on the server as you go. No corrections are shown during the test; your full report comes at the end.
        </p>
        <div className="flex items-center gap-2 text-sm text-zinc-500"><ShieldCheck className="h-4 w-4" /> <ExternalNote what="your recordings and written answers" /></div>
        <ErrorBox error={start.error} />
        <div className="flex flex-wrap gap-2 pt-1">
          <Button size="lg" onClick={() => void start.run()} loading={start.busy} disabled={!s.database.ok}>
            {inProgress ? 'Resume assessment' : 'Start my assessment'}
          </Button>
          {!s.config.api_key_set && <span className="self-center text-xs text-amber-600">Add an API key first for AI-scored sections.</span>}
        </div>
      </Card>
    </div>
  )
}

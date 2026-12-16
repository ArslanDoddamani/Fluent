import { ArrowRight, Send } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Recorder } from '../../components/Recorder'
import { BulletList, SectionTitle, type TaskProps } from '../../components/tasks/shared'
import { Badge, BasisBadge, Button, Card, ErrorBox, ExternalNote, InfoBox, Progress, Spinner, clsx, scoreTone } from '../../components/ui'
import { api, recordingUrl } from '../../lib/api'
import { useAction } from '../../lib/hooks'

type Msg = { role: string; content: string; recording_id?: number | null }
const SCORES: [string, string][] = [
  ['communication', 'Communication'],
  ['grammar', 'Grammar'],
  ['vocabulary', 'Vocabulary'],
  ['naturalness', 'Naturalness'],
]

export default function ConversationTask({ task, onChanged }: TaskProps) {
  const sc = task.content.scenario || {}
  const minTurns: number = task.content.min_turns || 6
  const report = task.result?.report
  const [msgs, setMsgs] = useState<Msg[]>(task.messages || [])
  const [text, setText] = useState('')
  const [voiceErr, setVoiceErr] = useState<string | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const turns = msgs.filter((m) => m.role === 'user').length

  const start = useAction(async () => {
    const r = await api.post(`/api/tasks/${task.id}/conversation/start`)
    setMsgs(r.messages)
  })
  useEffect(() => {
    if (!msgs.length && !report) void start.run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' })
  }, [msgs.length])

  const send = useAction(async () => {
    const t = text.trim()
    if (!t) return
    setMsgs((m) => [...m, { role: 'user', content: t }])
    setText('')
    try {
      const r = await api.post(`/api/tasks/${task.id}/conversation/message`, { text: t })
      setMsgs(r.messages)
    } catch (e) {
      setMsgs((m) => m.slice(0, -1))
      setText(t)
      throw e
    }
  })

  async function sendVoice(r: { wav: Blob }) {
    setVoiceErr(null)
    try {
      const res = await api.upload(`/api/tasks/${task.id}/conversation/voice`, { audio: r.wav })
      setMsgs(res.messages)
    } catch (e) {
      setVoiceErr(e instanceof Error ? e.message : String(e))
      throw e
    }
  }

  const finish = useAction(async () => {
    await api.post(`/api/tasks/${task.id}/conversation/finish`)
    await onChanged()
  })

  return (
    <div className="space-y-4">
      <Card className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">Conversation</Badge>
          <h2 className="font-semibold">{sc.title}</h2>
        </div>
        <div className="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <span className="text-zinc-500">Your partner: </span>
            {sc.partner_role}
          </div>
          <div>
            <span className="text-zinc-500">You are: </span>
            {sc.learner_role}
          </div>
        </div>
        <div className="text-sm">
          <span className="text-zinc-500">Goal: </span>
          {sc.goal}
        </div>
        <InfoBox>Your partner will not correct you during the conversation — just communicate. You'll get a full correction report at the end.</InfoBox>
      </Card>

      <Card className="p-0">
        <div className="max-h-[28rem] space-y-3 overflow-y-auto p-4" aria-live="polite">
          {msgs.map((m, i) => (
            <div key={i} className={clsx('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
              <div className={clsx('max-w-[80%] rounded-2xl px-4 py-2 text-sm', m.role === 'user' ? 'bg-brand-600 text-white' : 'bg-zinc-100 dark:bg-zinc-800')}>
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.role === 'user' && m.recording_id != null && <div className="mt-1 text-[10px] opacity-80">voice message</div>}
              </div>
            </div>
          ))}
          {(send.busy || start.busy) && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-zinc-100 px-4 py-2 dark:bg-zinc-800">
                <Spinner label="Typing…" />
              </div>
            </div>
          )}
          <div ref={end} />
        </div>
        <div className="space-y-3 border-t border-zinc-200 p-4 dark:border-zinc-800">
          <div className="flex items-center gap-3 text-xs text-zinc-500">
            <span>
              Your turns: {turns} / {minTurns}
            </span>
            <Progress value={(Math.min(turns, minTurns) / minTurns) * 100} className="flex-1" tone={turns >= minTurns ? 'green' : 'brand'} />
          </div>
          {!report && (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  void send.run()
                }}
                className="flex gap-2"
              >
                <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder="Type your reply…" disabled={send.busy || start.busy || !msgs.length} aria-label="Your reply" />
                <Button type="submit" disabled={!text.trim() || send.busy || !msgs.length}>
                  <Send className="h-4 w-4" /> Send
                </Button>
              </form>
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs text-zinc-500">or answer by voice:</span>
                <Recorder compact autoSubmit onSubmit={sendVoice} disabled={send.busy || !msgs.length} />
              </div>
              <ExternalNote what="your messages" />
              <ErrorBox error={voiceErr || send.error || start.error} onRetry={start.error ? () => void start.run() : undefined} />
              <div className="flex items-center justify-between">
                <span className="text-xs text-zinc-500">{turns >= minTurns ? 'You can finish whenever you are ready.' : `${minTurns - turns} more turn(s) before you can finish.`}</span>
                <Button onClick={() => void finish.run()} loading={finish.busy} disabled={turns < minTurns}>
                  Finish &amp; get feedback <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
              {finish.busy && <Spinner label="Writing your feedback report…" />}
              <ErrorBox error={finish.error} onRetry={() => void finish.run()} />
            </>
          )}
        </div>
      </Card>

      {report && (
        <Card className="space-y-2 border-brand-200 dark:border-brand-900">
          <div className="flex items-center gap-2">
            <div className="label">Conversation feedback</div>
            <BasisBadge basis="text" />
          </div>
          <p className="text-sm leading-relaxed">{report.overall}</p>
          <div className="grid grid-cols-2 gap-2 pt-2 sm:grid-cols-4">
            {SCORES.map(([k, label]) => {
              const v = report.scores?.[k]
              return (
                <div key={k} className="rounded-xl bg-zinc-50 p-3 text-center dark:bg-zinc-950/50">
                  <Badge tone={scoreTone(v)}>{v == null ? 'n/a' : Math.round(v)}</Badge>
                  <div className="mt-1 text-xs text-zinc-500">{label}</div>
                </div>
              )
            })}
          </div>
          {report.corrections?.length > 0 && (
            <>
              <SectionTitle>Corrections</SectionTitle>
              <div className="space-y-2">
                {report.corrections.map((c: any, i: number) => (
                  <div key={i} className="rounded-xl bg-zinc-50 p-3 text-sm dark:bg-zinc-950/50">
                    <div className="text-zinc-500 line-through">{c.original}</div>
                    <div className="font-medium text-emerald-700 dark:text-emerald-300">→ {c.improved}</div>
                    {c.why && <div className="text-zinc-600 dark:text-zinc-400">{c.why}</div>}
                  </div>
                ))}
              </div>
            </>
          )}
          {report.better_phrases?.length > 0 && (
            <>
              <SectionTitle>Better phrases to use</SectionTitle>
              <BulletList items={report.better_phrases} />
            </>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {report.strengths?.length > 0 && (
              <div>
                <SectionTitle>What went well</SectionTitle>
                <BulletList items={report.strengths} tone="good" />
              </div>
            )}
            {report.improvements?.length > 0 && (
              <div>
                <SectionTitle>Work on next</SectionTitle>
                <BulletList items={report.improvements} tone="todo" />
              </div>
            )}
          </div>
          {task.result?.voice && (
            <div className="mt-2 rounded-xl bg-zinc-50 p-3 text-sm dark:bg-zinc-950/50">
              <Badge tone="green">Measured</Badge> Voice turns: {task.result.voice.voice_turns} · fillers: {task.result.voice.fillers}
              {task.result.voice.fillers_per_minute != null && <> · {task.result.voice.fillers_per_minute} per minute</>}
            </div>
          )}
          {msgs.some((m) => m.recording_id != null) && (
            <div className="space-y-1 pt-2">
              <div className="label">Your voice turns</div>
              {msgs.filter((m) => m.recording_id != null).map((m, i) => (
                <audio key={i} controls src={recordingUrl(m.recording_id as number)} className="w-full" />
              ))}
            </div>
          )}
        </Card>
      )}
    </div>
  )
}

import { Check, Pause, Play, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Badge, Button, Card, ErrorBox, InfoBox, clsx } from '../../components/ui'
import { usePersistedUi, useDigitKeys, type TaskProps } from '../../components/tasks/shared'
import { api } from '../../lib/api'
import { useAction } from '../../lib/hooks'
import { playScript } from '../../lib/tts'

export default function ListeningTask({ task, onChanged }: TaskProps) {
  const c = task.content
  const questions: any[] = c.questions || []
  const graded = task.result?.graded
  const [ui, setUi] = usePersistedUi(task, { answers: questions.map(() => null) as (number | null)[], plays: 0 })
  const [playing, setPlaying] = useState(false)
  const [line, setLine] = useState(-1)
  const player = useRef<{ cancel: () => void } | null>(null)
  const [focusQ, setFocusQ] = useState(0)

  useEffect(() => () => player.current?.cancel(), [])

  function play() {
    if (playing) {
      player.current?.cancel()
      setPlaying(false)
      setLine(-1)
      return
    }
    setPlaying(true)
    setUi((u) => ({ plays: (u.plays || 0) + 1 }))
    const p = playScript(c.lines, c.rate || 1, (i) => setLine(i))
    player.current = p
    p.done.catch(() => {}).finally(() => {
      setPlaying(false)
      setLine(-1)
    })
  }

  const pick = (qi: number, oi: number) => setUi((u) => ({ answers: u.answers.map((a, k) => (k === qi ? oi : a)) }))
  useDigitKeys((n) => {
    const q = questions[focusQ]
    if (q && n < q.options.length) pick(focusQ, n)
  }, !graded)

  const submit = useAction(async () => {
    await api.post(`/api/tasks/${task.id}/listening/submit`, { answers: ui.answers })
    await onChanged()
  })
  const answered = ui.answers.filter((a) => a !== null && a !== undefined).length

  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <div className="flex items-center gap-2">
          <Badge tone="brand">Listening</Badge>
          <h2 className="font-semibold">{c.title}</h2>
        </div>
        {c.context && <p className="text-sm text-zinc-600 dark:text-zinc-400">{c.context}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={play} size="lg">
            {playing ? (
              <>
                <Pause className="h-4 w-4" /> Stop
              </>
            ) : (
              <>
                <Play className="h-4 w-4" /> {ui.plays ? 'Replay' : 'Play the clip'}
              </>
            )}
          </Button>
          <span className="text-sm text-zinc-500">Speed {c.rate}× · Played {ui.plays || 0} time{ui.plays === 1 ? '' : 's'}</span>
        </div>
        {playing && line >= 0 && <div className="text-xs text-zinc-500">Playing… (speaker {line + 1} of {c.lines.length})</div>}
        {!graded && <InfoBox>Listen as many times as you need. The transcript is shown after you submit. Press 1–4 to choose an answer for the highlighted question.</InfoBox>}
      </Card>

      {questions.map((q, qi) => {
        const r = graded?.results?.[qi]
        return (
          <Card key={qi} onClick={() => setFocusQ(qi)} className={clsx('space-y-3', !graded && focusQ === qi && 'ring-2 ring-brand-200 dark:ring-brand-800')}>
            <div className="font-medium">
              {qi + 1}. {q.question}
            </div>
            <div className="space-y-2" role="radiogroup">
              {q.options.map((o: string, oi: number) => {
                const chosen = (r ? r.your_answer : ui.answers[qi]) === oi
                const isAnswer = r && r.answer_index === oi
                return (
                  <button
                    key={oi}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    disabled={!!graded}
                    onClick={() => {
                      setFocusQ(qi)
                      pick(qi, oi)
                    }}
                    className={clsx(
                      'flex w-full items-center gap-3 rounded-xl border px-3 py-2 text-left text-sm transition-colors',
                      !r && chosen && 'border-brand-500 bg-brand-50 dark:bg-brand-900/30',
                      !r && !chosen && 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800',
                      isAnswer && 'border-emerald-500 bg-emerald-50 dark:bg-emerald-900/20',
                      r && chosen && !isAnswer && 'border-red-400 bg-red-50 dark:bg-red-900/20',
                    )}
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-zinc-100 text-xs font-medium dark:bg-zinc-800">{oi + 1}</span>
                    <span className="flex-1">{o}</span>
                    {isAnswer && <Check className="h-4 w-4 text-emerald-600" />}
                    {r && chosen && !isAnswer && <X className="h-4 w-4 text-red-600" />}
                  </button>
                )
              })}
            </div>
            {r && (
              <div className="text-sm text-zinc-700 dark:text-zinc-300">
                {r.your_answer == null && <div className="text-amber-600">You didn't answer this one.</div>}
                {r.explanation}
              </div>
            )}
          </Card>
        )
      })}

      {!graded && (
        <>
          <ErrorBox error={submit.error} onRetry={() => void submit.run()} />
          <div className="flex items-center justify-end gap-3">
            <span className="text-sm text-zinc-500">
              {answered} / {questions.length} answered
            </span>
            <Button onClick={() => void submit.run()} loading={submit.busy} disabled={answered === 0}>
              Submit answers
            </Button>
          </div>
        </>
      )}

      {graded && (
        <>
          <Card className="flex items-center justify-between">
            <div className="text-xl font-semibold">
              {graded.correct} / {graded.total} correct
            </div>
            <Badge tone="green">Objective</Badge>
          </Card>
          <Card className="space-y-2">
            <div className="label">Transcript</div>
            {graded.transcript?.map((l: any, i: number) => (
              <p key={i} className="text-sm">
                <b>{l.speaker}:</b> {l.text}
              </p>
            ))}
          </Card>
        </>
      )}
    </div>
  )
}

import { Eye, Mic, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { Recorder } from '../../components/Recorder'
import { SpeakingFeedback } from '../../components/SpeakingFeedback'
import { BulletList, type TaskProps } from '../../components/tasks/shared'
import { Badge, Button, Card, ConfidencePicker, ErrorBox, ExternalNote, InfoBox, Spinner } from '../../components/ui'
import { api } from '../../lib/api'
import { useAction } from '../../lib/hooks'

export default function SpeakingTask({ task, onChanged }: TaskProps) {
  const c = task.content
  const topic = c.topic || {}
  const target: number = c.target_seconds || 60
  const attempts: any[] = task.result?.attempts || []
  const [revealed, setRevealed] = useState(!c.no_preparation || attempts.length > 0)
  const [conf, setConf] = useState<number | null>(null)
  const [recording, setRecording] = useState(attempts.length === 0)
  const [analysing, setAnalysing] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const minSec = Math.round(Math.min(30, target / 2))

  const retry = useAction(async (idx: number) => {
    await api.post(`/api/tasks/${task.id}/speaking/retry/${idx}`)
    await onChanged()
  })

  async function upload(r: { wav: Blob }) {
    setAnalysing(true)
    setErr(null)
    try {
      await api.upload(`/api/tasks/${task.id}/speaking/record`, { audio: r.wav, self_confidence: conf ? String(conf) : undefined })
      await onChanged()
      setRecording(false)
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
      throw e
    } finally {
      setAnalysing(false)
    }
  }

  return (
    <div className="space-y-5">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">Speaking Studio</Badge>
          {topic.kind && <Badge>{topic.kind}</Badge>}
          <span className="text-sm text-zinc-500">Suggested duration: {target >= 90 ? `${Math.round((target / 60) * 10) / 10} min` : `${target} s`}</span>
        </div>
        {revealed ? (
          <>
            <h2 className="text-xl font-semibold">{topic.title}</h2>
            <p>{topic.prompt}</p>
            {topic.questions?.length > 0 && (
              <div>
                <div className="label mb-1">Guiding questions</div>
                <BulletList items={topic.questions} />
              </div>
            )}
          </>
        ) : (
          <div className="rounded-xl bg-amber-50 p-4 text-sm dark:bg-amber-900/20">
            <div className="font-medium">Unprepared challenge</div>
            <p className="mt-1">The topic stays hidden until you press record — just like a real conversation, you won't have time to prepare. Keep going even if you make mistakes.</p>
          </div>
        )}
        {c.tips?.length > 0 && (
          <div>
            <div className="label mb-1">{c.filler_drill ? 'Tips and filler drill' : 'Tips'}</div>
            <BulletList items={c.tips} tone="todo" />
          </div>
        )}
        <InfoBox>
          To complete this task you need an <b>analysed recording of at least {minSec} seconds</b> (the shorter of 30 s or half the target). You can record as many attempts as you like.
        </InfoBox>
      </Card>

      {analysing ? (
        <Card className="space-y-2 text-center">
          <Spinner label="Analysing your speech…" />
          <p className="text-sm text-zinc-500">Transcribing and evaluating — this can take 20–60 seconds. Please keep this page open.</p>
        </Card>
      ) : recording ? (
        <Card className="space-y-4">
          <div className="flex items-center gap-2 font-medium">
            <Mic className="h-4 w-4" /> {attempts.length ? `Attempt ${attempts.length + 1}` : 'Record your answer'}
          </div>
          <ConfidencePicker value={conf} onChange={setConf} label="Before you start: how confident do you feel? (optional)" />
          {!revealed ? (
            <Button size="lg" onClick={() => setRevealed(true)}>
              <Eye className="h-4 w-4" /> Reveal topic and start
            </Button>
          ) : (
            <Recorder onSubmit={upload} targetSeconds={target} prepSeconds={attempts.length === 0 && !c.no_preparation ? 30 : 0} submitLabel="Submit for analysis" />
          )}
          <ExternalNote what="your audio and transcript" />
          <ErrorBox error={err} />
          {attempts.length > 0 && (
            <Button variant="ghost" size="sm" onClick={() => setRecording(false)}>
              Cancel
            </Button>
          )}
        </Card>
      ) : (
        <div className="flex justify-end">
          <Button
            variant="secondary"
            onClick={() => {
              if (c.no_preparation) setRevealed(true)
              setRecording(true)
            }}
          >
            <Mic className="h-4 w-4" /> Record another attempt
          </Button>
        </div>
      )}

      {[...attempts.keys()].reverse().map((i) => {
        const a = attempts[i]
        return (
          <Card key={i} className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">Attempt {i + 1}</h3>
              {a.self_confidence && <Badge>Felt {a.self_confidence}/5 confident</Badge>}
            </div>
            {a.evaluation_error && (
              <ErrorBox error={`The AI evaluation failed: ${a.evaluation_error}`} />
            )}
            {a.evaluation_error && !a.evaluation && (
              <Button variant="secondary" onClick={() => void retry.run(i)} loading={retry.busy}>
                <RefreshCw className="h-4 w-4" /> Retry analysis
              </Button>
            )}
            <SpeakingFeedback attempt={a} />
          </Card>
        )
      })}
      <ErrorBox error={retry.error} />
    </div>
  )
}

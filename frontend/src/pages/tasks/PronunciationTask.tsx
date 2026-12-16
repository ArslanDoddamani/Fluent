import { RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { Recorder } from '../../components/Recorder'
import { BulletList, SectionTitle, type TaskProps } from '../../components/tasks/shared'
import { Badge, BasisBadge, Button, Card, ErrorBox, ExternalNote, InfoBox, Progress, SpeakButton, scoreTone } from '../../components/ui'
import { api, recordingUrl } from '../../lib/api'

const LABELS: Record<string, string> = {
  word_pronunciation: 'Word pronunciation',
  syllable_clarity: 'Syllable clarity',
  word_stress: 'Word stress',
  rhythm: 'Rhythm',
  intonation: 'Intonation',
  consonant_clarity: 'Consonants',
  vowel_clarity: 'Vowels',
  intelligibility: 'Intelligibility',
  consistency: 'Consistency',
}

function cleanTarget(t: string) {
  return t.replace('Your tricky words: ', '').replace(/[↗↘|]/g, '')
}

function Result({ r }: { r: any }) {
  const fb = r.feedback || {}
  const scores: Record<string, number | null> = r.scores || fb.scores || {}
  const unavailable: string[] = fb.unavailable || []
  return (
    <div className="space-y-3 rounded-xl bg-zinc-50 p-4 dark:bg-zinc-950/50">
      <div className="flex flex-wrap items-center gap-2">
        <BasisBadge basis={r.basis} />
        {r.word_match_ratio != null && <Badge tone={scoreTone(r.word_match_ratio * 100)}>{Math.round(r.word_match_ratio * 100)}% of words recognised</Badge>}
      </div>
      {r.basis === 'transcript' && (
        <InfoBox tone="amber">
          Audio-level analysis was <b>unavailable</b>, so no pronunciation scores were produced. Only a transcript-based check was done: how many of the target words a speech recogniser understood.
          {unavailable.length > 0 && <div className="mt-1 text-xs">{unavailable.join(' ')}</div>}
        </InfoBox>
      )}
      {fb.heard_text && (
        <div className="text-sm">
          <span className="text-zinc-500">Heard: </span>“{fb.heard_text}”
        </div>
      )}
      {r.basis === 'audio' && scores.target_accent_match != null && (
        <div className="flex items-center gap-4 rounded-xl border border-violet-200 bg-violet-50/60 p-3 dark:border-violet-900 dark:bg-violet-950/30">
          <div>
            <div className="text-xs text-violet-700 dark:text-violet-300">American accent match</div>
            <div className="text-2xl font-semibold tabular-nums">{Math.round(scores.target_accent_match)}</div>
          </div>
          <div className="flex-1 text-xs text-zinc-600 dark:text-zinc-300">
            How close this recording sounds to General American. Tracked separately from the clarity scores below.
            {fb.target_accent_notes?.length > 0 && (
              <ul className="mt-1 list-disc pl-4">{fb.target_accent_notes.map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>
            )}
          </div>
        </div>
      )}
      {r.basis === 'audio' && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(LABELS).map(([k, label]) => {
            const v = scores[k]
            return (
              <div key={k} className="rounded-xl bg-white p-3 dark:bg-zinc-900">
                <div className="text-xs text-zinc-500">{label}</div>
                {v == null ? (
                  <div className="mt-1 text-sm text-zinc-500" title={unavailable.join(' ')}>
                    Not measurable
                  </div>
                ) : (
                  <>
                    <div className="mt-1 text-lg font-semibold tabular-nums">{Math.round(v)}</div>
                    <Progress value={v} tone={v >= 75 ? 'green' : v >= 55 ? 'amber' : 'brand'} className="mt-1 h-1.5" />
                  </>
                )}
              </div>
            )
          })}
        </div>
      )}
      {r.basis === 'audio' && unavailable.length > 0 && <div className="text-xs text-zinc-500">Not measurable: {unavailable.join(' ')}</div>}
      {fb.word_issues?.length > 0 && (
        <>
          <SectionTitle>Words to work on</SectionTitle>
          <div className="space-y-2">
            {fb.word_issues.map((w: any, i: number) => (
              <div key={i} className="rounded-xl bg-white p-3 text-sm dark:bg-zinc-900">
                <b>{w.word}</b> {w.heard_as && <span className="text-zinc-500">— heard as “{w.heard_as}”</span>}
                <div>{w.issue}</div>
                {w.tip && <div className="text-brand-700 dark:text-brand-300">Tip: {w.tip}</div>}
              </div>
            ))}
          </div>
        </>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {fb.strengths?.length > 0 && (
          <div>
            <SectionTitle>Going well</SectionTitle>
            <BulletList items={fb.strengths} tone="good" />
          </div>
        )}
        {fb.improvements?.length > 0 && (
          <div>
            <SectionTitle>Improve</SectionTitle>
            <BulletList items={fb.improvements} tone="todo" />
          </div>
        )}
      </div>
      {fb.drills?.length > 0 && (
        <>
          <SectionTitle>Drills to try</SectionTitle>
          <BulletList items={fb.drills} />
        </>
      )}
      {r.recording_id != null && <audio controls src={recordingUrl(r.recording_id)} className="w-full" />}
    </div>
  )
}

export default function PronunciationTask({ task, onChanged }: TaskProps) {
  const c = task.content
  const targets: string[] = c.targets || []
  const results: Record<string, any> = task.result?.targets || {}
  const [active, setActive] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const done = Object.keys(results).length

  async function upload(i: number, wav: Blob) {
    setErr(null)
    try {
      await api.upload(`/api/tasks/${task.id}/pronunciation/${i}`, { audio: wav })
      await onChanged()
      setActive(null)
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
      throw e
    }
  }

  return (
    <div className="space-y-4">
      <Card className="space-y-2">
        <div className="flex items-center gap-2">
          <Badge tone="brand">Pronunciation Studio</Badge>
          <h2 className="font-semibold">{c.focus}</h2>
        </div>
        <p className="text-sm">{c.guidance}</p>
        {c.accent_goal === 'en-US' ? (
          <InfoBox>
            {c.american_drill ? <><b>American accent drill.</b> </> : null}
            Your goal is a <b>General American</b> accent. Listen to the reference audio (American voice), copy it, and
            each recording gets an <b>American accent match</b> score alongside the clarity scores. Clarity and accent are
            scored separately: clear Indian-English speech is still clear.
          </InfoBox>
        ) : c.accent_goal === 'en-GB' ? (
          <InfoBox>Your goal is a <b>British</b> accent: each recording gets an accent match score alongside the clarity scores.</InfoBox>
        ) : (
          <InfoBox>The goal is to be clearly understood — your own accent is welcome. We look at clarity, stress and rhythm. (You can set an accent goal in Settings.)</InfoBox>
        )}
        <div className="flex items-center gap-3 text-sm text-zinc-500">
          <span>
            {done} / {targets.length} recorded
          </span>
          <Progress value={targets.length ? (done / targets.length) * 100 : 0} className="flex-1" />
        </div>
      </Card>
      {targets.map((t, i) => {
        const r = results[String(i)]
        return (
          <Card key={i} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="label">Target {i + 1}</div>
                <p className="mt-1 text-lg font-medium">{cleanTarget(t)}</p>
              </div>
              <SpeakButton text={cleanTarget(t).split('(')[0]} label="Reference audio" rate={0.9} />
            </div>
            {r && <Result r={r} />}
            {active === i ? (
              <>
                <Recorder compact onSubmit={(rec) => upload(i, rec.wav)} submitLabel="Analyse" />
                <ExternalNote what="your audio" />
                <Button variant="ghost" size="sm" onClick={() => setActive(null)}>
                  Cancel
                </Button>
              </>
            ) : (
              <Button variant={r ? 'secondary' : 'primary'} onClick={() => setActive(i)}>
                {r ? (
                  <>
                    <RefreshCw className="h-4 w-4" /> Record again
                  </>
                ) : (
                  'Record this'
                )}
              </Button>
            )}
          </Card>
        )
      })}
      <ErrorBox error={err} />
    </div>
  )
}

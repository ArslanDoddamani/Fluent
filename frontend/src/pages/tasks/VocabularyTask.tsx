import { ArrowLeft, ArrowRight, Check, X } from 'lucide-react'
import { useEffect } from 'react'
import { Badge, Button, Card, ErrorBox, ExternalNote, InfoBox, Progress, SpeakButton, clsx } from '../../components/ui'
import { usePersistedUi, type TaskProps } from '../../components/tasks/shared'
import { api } from '../../lib/api'
import { useAction } from '../../lib/hooks'

export default function VocabularyTask({ task, onChanged }: TaskProps) {
  const view = task.view || { new_words: [], review_words: [], quiz: [] }
  const cards: any[] = [...view.new_words, ...view.review_words]
  const quizResult = task.result?.quiz
  const [ui, setUi] = usePersistedUi(task, { stage: 'study', card: 0, answers: {} as Record<string, string> })
  const stage: string = quizResult ? 'done' : ui.stage
  const idx = Math.min(ui.card, Math.max(0, cards.length - 1))
  const card = cards[idx]

  const submit = useAction(async () => {
    const answers = view.quiz.map((q: any) => ({ item_id: q.item_id, type: q.type, value: ui.answers[`${q.type}-${q.item_id}`] || '' }))
    await api.post(`/api/tasks/${task.id}/vocabulary/submit`, { answers })
    await onChanged()
  })

  useEffect(() => {
    if (stage !== 'study') return
    const f = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA') return
      if (e.key === 'ArrowRight') setUi({ card: Math.min(cards.length - 1, idx + 1) })
      if (e.key === 'ArrowLeft') setUi({ card: Math.max(0, idx - 1) })
    }
    window.addEventListener('keydown', f)
    return () => window.removeEventListener('keydown', f)
  }, [stage, idx, cards.length, setUi])

  if (!cards.length) return <InfoBox>No vocabulary words are available for this task.</InfoBox>

  if (stage === 'study' && card) {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3 text-sm text-zinc-500">
          <span>
            Word {idx + 1} of {cards.length}
          </span>
          <Progress value={((idx + 1) / cards.length) * 100} className="flex-1" />
        </div>
        <Card className="space-y-4 p-7">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">{card.category}</Badge>
            {card.review && <Badge tone="amber">Review</Badge>}
            <Badge>{card.part_of_speech}</Badge>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-4xl font-semibold tracking-tight">{card.word}</h2>
            <SpeakButton text={card.word} label="Hear it" />
            {card.pronunciation && <span className="text-zinc-500">{card.pronunciation}</span>}
          </div>
          <p className="text-lg">{card.meaning}</p>
          <div className="rounded-xl bg-zinc-50 p-4 dark:bg-zinc-950/50">
            <div className="label mb-1">Example</div>
            <div className="flex items-start gap-2">
              <p className="flex-1 italic">“{card.example}”</p>
              <SpeakButton text={card.example} />
            </div>
          </div>
          {card.usage && (
            <div>
              <div className="label mb-1">Common usage</div>
              <p className="text-sm">{card.usage}</p>
            </div>
          )}
          {card.synonyms?.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-zinc-500">Similar:</span>
              {card.synonyms.map((s: string) => (
                <Badge key={s}>{s}</Badge>
              ))}
            </div>
          )}
        </Card>
        <div className="flex items-center justify-between">
          <Button variant="secondary" onClick={() => setUi({ card: idx - 1 })} disabled={idx === 0}>
            <ArrowLeft className="h-4 w-4" /> Previous
          </Button>
          {idx < cards.length - 1 ? (
            <Button onClick={() => setUi({ card: idx + 1 })}>
              Next <ArrowRight className="h-4 w-4" />
            </Button>
          ) : (
            <Button onClick={() => setUi({ stage: 'quiz' })}>I'm ready for the quiz</Button>
          )}
        </div>
        <div className="text-center text-xs text-zinc-500">Use the ← → arrow keys to move between cards.</div>
        {idx < cards.length - 1 && (
          <div className="text-center">
            <button className="text-sm text-brand-600 hover:underline" onClick={() => setUi({ stage: 'quiz' })}>
              Skip to the quiz
            </button>
          </div>
        )}
      </div>
    )
  }

  if (stage === 'quiz') {
    const complete = view.quiz.every((q: any) => (ui.answers[`${q.type}-${q.item_id}`] || '').trim())
    return (
      <div className="space-y-4">
        <InfoBox>The cards are hidden now — recalling a word from memory is what makes it stick. Words are rescheduled by spaced repetition based on how you do.</InfoBox>
        {view.quiz.map((q: any, i: number) => {
          const key = `${q.type}-${q.item_id}`
          return (
            <Card key={key} className="space-y-3">
              <div className="flex items-center gap-2 text-xs text-zinc-500">
                <span>Question {i + 1}</span>
                <Badge>{q.type === 'recall' ? 'Recall the word' : 'Use it in a sentence'}</Badge>
              </div>
              <p className="font-medium">{q.prompt}</p>
              {q.type === 'recall' && <p className="text-sm text-zinc-500">Hint: {q.hint}</p>}
              <input
                className="input"
                value={ui.answers[key] || ''}
                onChange={(e) => setUi((u) => ({ answers: { ...u.answers, [key]: e.target.value } }))}
                placeholder={q.type === 'recall' ? 'Type the word' : 'Write your own sentence'}
                spellCheck={false}
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
                aria-label={q.prompt}
              />
              {q.type === 'usage' && <ExternalNote what="your sentence" />}
            </Card>
          )
        })}
        <ErrorBox error={submit.error} onRetry={() => void submit.run()} />
        <div className="flex items-center justify-between">
          <Button variant="secondary" onClick={() => setUi({ stage: 'study' })}>
            <ArrowLeft className="h-4 w-4" /> Back to cards
          </Button>
          <Button onClick={() => void submit.run()} loading={submit.busy} disabled={!complete}>
            Submit answers
          </Button>
        </div>
        {!complete && <div className="text-right text-xs text-zinc-500">Answer every question to submit (a guess is fine).</div>}
      </div>
    )
  }

  const results: any[] = quizResult?.results || []
  const word = (id: number) => cards.find((c) => c.id === id)?.word
  return (
    <div className="space-y-4">
      <Card className="flex items-center justify-between">
        <div>
          <div className="label">Quiz result</div>
          <div className="text-2xl font-semibold">
            {quizResult.correct} / {quizResult.total} correct
          </div>
        </div>
        <Badge tone="green">Objective</Badge>
      </Card>
      <InfoBox>Each word has been rescheduled by spaced repetition: words you missed come back soon, words you knew come back later.</InfoBox>
      {results.map((r, i) => (
        <Card key={i} className={clsx('space-y-1 border-l-4', r.correct ? 'border-l-emerald-500' : 'border-l-red-500')}>
          <div className="flex items-center gap-2 font-medium">
            {r.correct ? <Check className="h-4 w-4 text-emerald-600" /> : <X className="h-4 w-4 text-red-600" />}
            {word(r.item_id) || r.answer}
            <Badge>{r.type === 'recall' ? 'Recall' : 'Usage'}</Badge>
          </div>
          {r.sentence && <div className="text-sm text-zinc-600 dark:text-zinc-400">You wrote: “{r.sentence}”</div>}
          <div className="text-sm">{r.feedback}</div>
          {r.improved && (
            <div className="rounded-lg bg-emerald-50 p-2 text-sm dark:bg-emerald-900/20">
              <span className="font-medium">Improved: </span>
              {r.improved}
            </div>
          )}
        </Card>
      ))}
    </div>
  )
}

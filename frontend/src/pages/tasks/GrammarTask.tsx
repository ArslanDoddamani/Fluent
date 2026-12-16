import { Check, X } from 'lucide-react'
import { Badge, Button, Card, ErrorBox, InfoBox, clsx } from '../../components/ui'
import { usePersistedUi, type TaskProps } from '../../components/tasks/shared'
import { api } from '../../lib/api'
import { useAction } from '../../lib/hooks'

const KIND: Record<string, string> = {
  mcq: 'Choose',
  fill_blank: 'Fill in the blank',
  correct_sentence: 'Correct the sentence',
  rewrite_natural: 'Make it sound natural',
  formalize: 'Make it formal',
  question_form: 'Make a question',
}

export default function GrammarTask({ task, onChanged }: TaskProps) {
  const c = task.content
  const items: any[] = c.items || []
  const graded = task.result?.graded
  const [ui, setUi] = usePersistedUi(task, { answers: items.map(() => '') as string[] })
  const set = (i: number, v: string) => setUi((u) => ({ answers: items.map((_, k) => (k === i ? v : u.answers[k] || '')) }))
  const submit = useAction(async () => {
    await api.post(`/api/tasks/${task.id}/grammar/submit`, { answers: items.map((_, i) => ui.answers[i] || '') })
    await onChanged()
  })
  const filled = items.filter((_, i) => (ui.answers[i] || '').trim()).length

  return (
    <div className="space-y-4">
      <Card className="space-y-1">
        <div className="flex items-center gap-2">
          <Badge tone="brand">Grammar</Badge>
          <h2 className="font-semibold">{c.focus}</h2>
        </div>
        <p className="text-sm text-zinc-500">Answer every item, then submit once. Free-text answers are checked for meaning and grammar, not only exact wording.</p>
      </Card>
      {graded && (
        <Card className="flex items-center justify-between">
          <div className="text-xl font-semibold">
            {graded.correct} / {graded.total} correct
          </div>
          <Badge tone="green">Objective + AI check</Badge>
        </Card>
      )}
      {items.map((it, i) => {
        const r = graded?.results?.[i]
        return (
          <Card key={i} className={clsx('space-y-3', r && 'border-l-4', r && (r.correct ? 'border-l-emerald-500' : 'border-l-red-500'))}>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-zinc-500">{i + 1}.</span>
              <Badge>{KIND[it.type] || it.type}</Badge>
              {it.review && <Badge tone="amber">From your speaking</Badge>}
              {it.category && <span className="text-zinc-400">{it.category}</span>}
            </div>
            <p className="font-medium">{it.prompt}</p>
            {it.type === 'mcq' ? (
              <div className="space-y-2" role="radiogroup">
                {(it.options || []).map((o: string, oi: number) => {
                  const chosen = (r ? r.your_answer : ui.answers[i]) === o
                  return (
                    <button
                      key={oi}
                      type="button"
                      role="radio"
                      aria-checked={chosen}
                      disabled={!!graded}
                      onClick={() => set(i, o)}
                      className={clsx(
                        'flex w-full items-center gap-3 rounded-xl border px-3 py-2 text-left text-sm',
                        chosen ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30' : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800',
                      )}
                    >
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-zinc-100 text-xs font-medium dark:bg-zinc-800">{oi + 1}</span>
                      {o}
                    </button>
                  )
                })}
              </div>
            ) : (
              <input
                className="input"
                value={r ? r.your_answer : ui.answers[i] || ''}
                disabled={!!graded}
                onChange={(e) => set(i, e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && filled === items.length && !graded) void submit.run()
                }}
                placeholder="Your answer"
                aria-label={it.prompt}
                spellCheck={false}
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
              />
            )}
            {r && (
              <div className="space-y-1 text-sm">
                <div className={clsx('flex items-center gap-1 font-medium', r.correct ? 'text-emerald-700 dark:text-emerald-300' : 'text-red-700 dark:text-red-300')}>
                  {r.correct ? <Check className="h-4 w-4" /> : <X className="h-4 w-4" />} {r.correct ? 'Correct' : 'Not quite'}
                </div>
                {!r.correct && (
                  <div>
                    Your answer: <span className="text-zinc-600 dark:text-zinc-400">{r.your_answer || '(blank)'}</span>
                  </div>
                )}
                <div>
                  Model answer: <b>{r.model_answer}</b>
                </div>
                {r.feedback && <div className="text-zinc-700 dark:text-zinc-300">{r.feedback}</div>}
                {r.explanation && r.explanation !== r.feedback && <div className="text-zinc-500">{r.explanation}</div>}
              </div>
            )}
          </Card>
        )
      })}
      {!graded && (
        <>
          {filled < items.length && <InfoBox>{items.length - filled} item(s) still blank. Blank answers count as incorrect.</InfoBox>}
          <ErrorBox error={submit.error} onRetry={() => void submit.run()} />
          <div className="flex justify-end">
            <Button size="lg" onClick={() => void submit.run()} loading={submit.busy} disabled={filled === 0}>
              Submit all answers
            </Button>
          </div>
        </>
      )}
    </div>
  )
}

import { Check, Eye, EyeOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Badge, Button, Card, ErrorBox, InfoBox, Progress, SpeakButton } from '../../components/ui'
import { DiffWord, type TaskProps } from '../../components/tasks/shared'
import { api } from '../../lib/api'
import { useAction } from '../../lib/hooks'
import { decodeB64 } from '../../lib/tts'

type Prog = Record<string, { first_correct?: boolean; needs_retry?: boolean; retried_ok?: boolean; attempt?: string }>
type Fb = {
  correct: boolean
  word?: string
  your?: string
  diagnosis?: { pattern?: string; explanation?: string; memory_tip?: string } | null
  step: 'result' | 'study' | 'cover'
  retryMiss?: string
}

const isFinished = (p?: Prog[string]) => !!p && 'first_correct' in p && !(p.needs_retry && !p.retried_ok)

const PROMPTS: Record<string, string> = {
  listen: 'Listen, then type the word you hear.',
  meaning: 'Type the word that matches this meaning.',
  missing: 'Fill in the missing letters — type the whole word.',
  correct: 'This word is spelled wrong. Type the correct spelling.',
  dictation: 'Listen to the sentence and type it exactly as you hear it.',
  sentence: 'Listen to the word, then write your own sentence that uses it.',
}

const inputProps = { spellCheck: false, autoComplete: 'off', autoCorrect: 'off', autoCapitalize: 'off' } as const

export default function SpellingTask({ task, onChanged }: TaskProps) {
  const items: any[] = task.content?.items || []
  const [prog, setProg] = useState<Prog>(() => (task.state?.items as Prog) || {})
  const firstOpen = () => items.findIndex((it) => !isFinished((task.state?.items || {})[it.key]))
  const [cursor, setCursor] = useState(() => Math.max(0, firstOpen()))
  const [value, setValue] = useState('')
  const [fb, setFb] = useState<Fb | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const item = items[cursor]
  const finishedCount = items.filter((it) => isFinished(prog[it.key])).length
  const allDone = items.length > 0 && finishedCount === items.length && !fb
  const st = item ? prog[item.key] : undefined

  // Resume mid-correction: the item needs a retry but the correct word isn't known to the page yet.
  const needsResume = !!item && !fb && !!st?.needs_retry && !st?.retried_ok

  useEffect(() => {
    inputRef.current?.focus()
  }, [cursor, fb?.step])

  const answer = useAction(async (retry: boolean, val: string) => {
    const r = await api.post(`/api/tasks/${task.id}/spelling/answer`, { key: item.key, value: val, retry })
    if (r.item_state) setProg((p) => ({ ...p, [item.key]: r.item_state }))
    await onChanged()
    return r
  })

  async function submitFirst() {
    if (!value.trim()) return
    const r = await answer.run(false, value)
    if (!r) return
    if (r.correct) setFb({ correct: true, step: 'result' })
    else setFb({ correct: false, word: r.correct_spelling, your: r.your_spelling || value, diagnosis: r.diagnosis, step: 'result' })
    setValue('')
  }

  async function submitRetry() {
    if (!value.trim()) return
    const r = await answer.run(true, value)
    if (!r) return
    if (r.correct) setFb({ correct: true, step: 'result' })
    else setFb((f) => ({ ...(f as Fb), word: r.correct_spelling || f?.word, step: 'study', retryMiss: value }))
    setValue('')
  }

  function reveal() {
    // the server keeps the already-revealed correct spelling in the item state
    const word = (st as any)?.correct_spelling as string | undefined
    if (word) setFb({ correct: false, word, your: st?.attempt, step: 'study' })
  }

  function next() {
    setFb(null)
    setValue('')
    const after = items.findIndex((it, i) => i > cursor && !isFinished(prog[it.key]))
    const any = after >= 0 ? after : items.findIndex((it) => !isFinished(prog[it.key]))
    if (any >= 0) setCursor(any)
  }

  if (!items.length) return <InfoBox>No spelling words for this task.</InfoBox>

  if (allDone || !item) {
    const firstTry = items.filter((it) => prog[it.key]?.first_correct).length
    return (
      <Card className="space-y-2 text-center">
        <Check className="mx-auto h-8 w-8 text-emerald-600" />
        <div className="text-lg font-semibold">All words done</div>
        <div className="text-sm text-zinc-500">
          {firstTry} of {items.length} correct on the first try. Missed words are scheduled to come back for review.
        </div>
      </Card>
    )
  }

  const word = fb?.word
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 text-sm text-zinc-500">
        <span>
          {finishedCount} / {items.length} done
        </span>
        <Progress value={(finishedCount / items.length) * 100} className="flex-1" />
      </div>

      <Card className="space-y-4 p-6">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">{item.type}</Badge>
          {item.review && <Badge tone="amber">Review</Badge>}
          <span className="text-sm text-zinc-500">{PROMPTS[item.type]}</span>
        </div>

        {/* ---- question ---- */}
        {!fb && !needsResume && (
          <>
            <div className="space-y-2">
              {(item.type === 'listen' || item.type === 'sentence') && <SpeakButton text={decodeB64(item.speak)} label="Play the word" />}
              {item.type === 'dictation' && <SpeakButton text={decodeB64(item.speak_sentence)} label="Play the sentence" />}
              {item.type === 'meaning' && (
                <>
                  <p className="text-lg">{item.meaning}</p>
                  {item.hint && <p className="text-sm text-zinc-500">Hint: {item.hint}</p>}
                </>
              )}
              {(item.type === 'missing' || item.type === 'correct') && <div className="font-mono text-3xl tracking-widest">{item.display}</div>}
              {item.meaning && (item.type === 'listen' || item.type === 'missing' || item.type === 'correct' || item.type === 'sentence') && (
                <p className="text-sm text-zinc-500">Meaning: {item.meaning}</p>
              )}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void submitFirst()
              }}
              className="flex gap-2"
            >
              <input ref={inputRef} className="input" value={value} onChange={(e) => setValue(e.target.value)} placeholder={item.type === 'dictation' || item.type === 'sentence' ? 'Type a sentence' : 'Type the word'} aria-label="Your answer" {...inputProps} />
              <Button type="submit" loading={answer.busy} disabled={!value.trim()}>
                Check
              </Button>
            </form>
          </>
        )}

        {needsResume && (
          <div className="space-y-3">
            <InfoBox tone="amber">You missed this word earlier (you wrote “{st?.attempt}”). Finish the Look-Cover-Write-Check step to lock it in.</InfoBox>
            <Button onClick={reveal}>
              <Eye className="h-4 w-4" /> Show me the correct spelling
            </Button>
          </div>
        )}

        {/* ---- feedback ---- */}
        {fb?.correct && fb.step === 'result' && (
          <div className="space-y-3">
            <div className="flex items-center gap-2 font-medium text-emerald-700 dark:text-emerald-300">
              <Check className="h-5 w-5" /> {st?.needs_retry ? 'Spelled correctly from memory — well done.' : 'Correct!'}
            </div>
            <Button onClick={next} autoFocus>
              {finishedCount >= items.length ? 'Finish' : 'Next word'}
            </Button>
          </div>
        )}

        {fb && !fb.correct && word && (
          <div className="space-y-4">
            {fb.step === 'result' || fb.step === 'study' ? (
              <>
                {fb.retryMiss ? (
                  <div className="text-sm text-red-700 dark:text-red-300">Not quite — you wrote “{fb.retryMiss}”. Look at the word again, then try once more.</div>
                ) : (
                  <div className="text-sm font-medium text-red-700 dark:text-red-300">Not quite.</div>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  {fb.your && (
                    <div className="rounded-xl bg-red-50 p-3 dark:bg-red-900/20">
                      <div className="label mb-1">You wrote</div>
                      <DiffWord value={fb.your} against={word} tone="bad" />
                    </div>
                  )}
                  <div className="rounded-xl bg-emerald-50 p-3 dark:bg-emerald-900/20">
                    <div className="label mb-1">Correct spelling</div>
                    <DiffWord value={word} against={fb.your || ''} tone="good" />
                    <SpeakButton text={word} className="ml-2" />
                  </div>
                </div>
                {fb.diagnosis && (fb.diagnosis.pattern || fb.diagnosis.explanation || fb.diagnosis.memory_tip) && (
                  <div className="space-y-1 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
                    {fb.diagnosis.pattern && <div className="font-medium">{fb.diagnosis.pattern}</div>}
                    {fb.diagnosis.explanation && <div>{fb.diagnosis.explanation}</div>}
                    {fb.diagnosis.memory_tip && <div className="text-brand-700 dark:text-brand-300">Memory tip: {fb.diagnosis.memory_tip}</div>}
                  </div>
                )}
                <div className="rounded-xl bg-zinc-50 p-3 text-sm dark:bg-zinc-950/50">
                  <b>Look · Cover · Write · Check.</b> Study the word, then cover it and type it from memory.
                </div>
                <Button onClick={() => setFb({ ...fb, step: 'cover' })} autoFocus>
                  <EyeOff className="h-4 w-4" /> Cover it — I'll type it from memory
                </Button>
              </>
            ) : (
              <>
                <div className="flex items-center gap-2 text-sm text-zinc-600 dark:text-zinc-300">
                  <EyeOff className="h-4 w-4" /> The word is hidden. Type it from memory.
                  <SpeakButton text={word} label="Hear it" />
                </div>
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    void submitRetry()
                  }}
                  className="flex gap-2"
                >
                  <input ref={inputRef} className="input" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Type the word from memory" aria-label="Spell the word from memory" {...inputProps} />
                  <Button type="submit" loading={answer.busy} disabled={!value.trim()}>
                    Check
                  </Button>
                </form>
              </>
            )}
          </div>
        )}
        <ErrorBox error={answer.error} />
      </Card>
    </div>
  )
}

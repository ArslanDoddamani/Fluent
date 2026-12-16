import {
  ArrowRight, BookOpen, Coffee, Rocket, CheckCircle2, CircleDashed, ClipboardCheck, Clock, Ear, Flame, Loader2, MessagesSquare, Mic,
  PenLine, PlayCircle, RefreshCw, Speech, SpellCheck2, Sparkles, TriangleAlert,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Badge, Button, Card, ConfidencePicker, ErrorBox, InfoBox, Loading, Progress, ScoreRing, Stat, clsx } from '../components/ui'
import { api } from '../lib/api'
import { useAction, useApi } from '../lib/hooks'
import { fmt } from '../lib/skills'

const ICONS: Record<string, ReactNode> = {
  vocabulary: <BookOpen className="h-5 w-5" />, spelling: <SpellCheck2 className="h-5 w-5" />, speaking: <Mic className="h-5 w-5" />,
  pronunciation: <Speech className="h-5 w-5" />, listening: <Ear className="h-5 w-5" />, grammar: <PenLine className="h-5 w-5" />,
  conversation: <MessagesSquare className="h-5 w-5" />, assessment: <ClipboardCheck className="h-5 w-5" />,
}
const MINUTES: Record<string, number> = { vocabulary: 8, spelling: 7, speaking: 8, pronunciation: 6, listening: 5, grammar: 7, conversation: 8, assessment: 30 }

export default function Today() {
  const nav = useNavigate()
  const today = useApi<any>('/api/today', { pollWhile: (d) => !!d?.lesson?.generating })
  const dash = useApi<any>('/api/progress/dashboard')
  const [conf, setConf] = useState<number | null>(null)
  const [askBreak, setAskBreak] = useState(false)
  const [reason, setReason] = useState('')
  const startBreak = useAction(async () => {
    today.setData(await api.post('/api/break/start', { reason }))
    setAskBreak(false)
    setReason('')
  })
  const endBreak = useAction(async () => today.setData(await api.post('/api/break/end')))
  const startProgramme = useAction(async () => today.setData(await api.post('/api/programme/start')))
  const plan = useApi<any>(today.data?.state === 'ready_to_start' ? '/api/plan' : null)
  const startNext = useAction(async () => {
    const d = await api.post('/api/today/start-next')
    today.setData(d)
  })
  const retry = useAction(async (id: number) => {
    await api.post(`/api/tasks/${id}/retry-generation`)
    await today.reload(true)
  })

  if (today.loading && !today.data) return <Loading label="Loading today's plan…" />
  if (today.error) return <ErrorBox error={today.error} onRetry={() => today.reload()} />
  const t = today.data
  if (!t) return null
  if (t.state === 'onboarding') return <Navigate to="/welcome" replace />
  const lesson = t.lesson
  const d = dash.data
  const sched = t.schedule || {}
  const fmtDate = (s?: string) => (s ? new Date(s + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '')
  const nextTask = lesson?.tasks.find((x: any) => x.id === lesson.next_task_id)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-sm text-zinc-500">
            {new Date(t.calendar_date + 'T00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}
          </div>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">
            {t.state === 'program_complete' ? 'Programme complete'
              : t.state === 'ready_to_start' ? 'Ready when you are'
              : <>Day {lesson?.day} <span className="text-zinc-400">/ 90</span></>}
          </h1>
          {lesson && (
            <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-zinc-500">
              {lesson.phase && <Badge tone="brand">Phase {lesson.phase.number} · {lesson.phase.name}</Badge>}
              <span>{lesson.theme}</span>
              {lesson.assessment_kind && <Badge tone="violet">Checkpoint assessment today</Badge>}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {sched.projected_finish && t.state !== 'program_complete' && t.state !== 'ready_to_start' && (
            <div className="text-right text-xs text-zinc-500">
              <div>Day 90 on <span className="font-medium text-zinc-700 dark:text-zinc-200">{fmtDate(sched.projected_finish)}</span></div>
              {sched.days_shifted > 0 && <div>moved {sched.days_shifted} day{sched.days_shifted === 1 ? '' : 's'} (breaks and missed days)</div>}
            </div>
          )}
          {t.state !== 'on_break' && t.state !== 'program_complete' && t.state !== 'ready_to_start' && (
            <Button variant="secondary" size="sm" onClick={() => setAskBreak(true)}><Coffee className="h-4 w-4" /> Take a break</Button>
          )}
          <div className="flex items-center gap-2 rounded-xl border border-zinc-200 bg-white px-3 py-2 dark:border-zinc-800 dark:bg-zinc-900">
            <Flame className={clsx('h-5 w-5', t.streak.current ? 'text-orange-500' : 'text-zinc-400')} />
            <div className="text-sm"><span className="font-semibold tabular-nums">{t.streak.current}</span> day streak</div>
          </div>
        </div>
      </div>

      {t.state === 'ready_to_start' && (
        <Card className="overflow-hidden p-0">
          <div className="bg-gradient-to-br from-brand-50 to-white p-8 dark:from-brand-900/30 dark:to-zinc-900">
            <Rocket className="h-9 w-9 text-brand-600" />
            <h2 className="mt-3 text-2xl font-semibold tracking-tight">Your 90-day plan is ready</h2>
            <p className="mt-2 max-w-2xl text-zinc-600 dark:text-zinc-300">
              {plan.data?.summary || 'Your baseline assessment is complete and your personalised plan has been built.'}
            </p>
            {plan.data?.priorities?.length > 0 && (
              <ul className="mt-4 space-y-1 text-sm text-zinc-600 dark:text-zinc-300">
                {plan.data.priorities.slice(0, 3).map((p: any, i: number) => (
                  <li key={i} className="flex gap-2"><span className="text-brand-600">•</span><span><b>{p.weakness}</b> — {p.success_measure}</span></li>
                ))}
              </ul>
            )}
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Button size="lg" onClick={() => startProgramme.run()} loading={startProgramme.busy}>
                <PlayCircle className="h-5 w-5" /> Start Day 1 today
              </Button>
              <Link to="/plan" className="text-sm text-brand-600 hover:underline dark:text-brand-300">Review the plan first →</Link>
            </div>
            <p className="mt-3 text-sm text-zinc-500">
              Nothing starts until you press Start — come back any day. If you start today, Day 90 will be on{' '}
              <b>{fmtDate(sched.projected_finish)}</b>.
            </p>
            <ErrorBox error={startProgramme.error} className="mt-3" />
          </div>
        </Card>
      )}

      {askBreak && (
        <Card className="border-amber-200 bg-amber-50/50 dark:border-amber-900 dark:bg-amber-950/20">
          <div className="flex items-start gap-4">
            <Coffee className="mt-1 h-6 w-6 text-amber-600" />
            <div className="flex-1 space-y-3">
              <div>
                <div className="font-semibold">Take a break?</div>
                <div className="text-sm text-zinc-600 dark:text-zinc-300">
                  Take as many days as you need. Nothing is lost: no new days start while you're away, your streak is kept,
                  {lesson && lesson.status !== 'completed' ? ` Day ${lesson.day} stays exactly where you left it,` : ''} and your
                  Day 90 date moves automatically when you come back.
                </div>
              </div>
              <input className="input max-w-md" placeholder="Reason (optional) — e.g. travel, deadline, unwell" value={reason}
                onChange={(e) => setReason(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && startBreak.run()} />
              <div className="flex gap-2">
                <Button onClick={() => startBreak.run()} loading={startBreak.busy}>Start break</Button>
                <Button variant="ghost" onClick={() => setAskBreak(false)}>Cancel</Button>
              </div>
              <ErrorBox error={startBreak.error} />
            </div>
          </div>
        </Card>
      )}

      {t.state === 'on_break' && sched.on_break && (
        <Card className="py-10 text-center">
          <Coffee className="mx-auto h-10 w-10 text-amber-500" />
          <div className="mt-3 text-xl font-semibold">You're on a break</div>
          <div className="mt-1 text-sm text-zinc-500">
            Since {fmtDate(sched.on_break.since)} · {sched.on_break.days} day{sched.on_break.days === 1 ? '' : 's'}
            {sched.on_break.reason ? ` · ${sched.on_break.reason}` : ''}
          </div>
          <p className="mx-auto mt-3 max-w-md text-sm text-zinc-600 dark:text-zinc-300">
            Your progress, streak and review schedule are safe.
            {lesson && lesson.status !== 'completed' ? ` You'll continue Day ${lesson.day} where you left off.` : ` You'll continue with Day ${(lesson?.day ?? 0) + 1}.`}
            {' '}If you resume today, Day 90 will be on <b>{fmtDate(sched.projected_finish)}</b>.
          </p>
          <Button size="lg" className="mt-5" onClick={() => endBreak.run()} loading={endBreak.busy}>
            <PlayCircle className="h-4 w-4" /> Resume training
          </Button>
          <ErrorBox error={endBreak.error} className="mx-auto mt-3 max-w-md text-left" />
        </Card>
      )}

      {t.state === 'day_complete' && (
        <Card className="border-emerald-200 bg-emerald-50/60 dark:border-emerald-900 dark:bg-emerald-950/30">
          <div className="flex flex-wrap items-start gap-4">
            <CheckCircle2 className="h-8 w-8 text-emerald-600" />
            <div className="flex-1 space-y-3">
              <div>
                <div className="text-lg font-semibold">Day {lesson.day} complete — well done.</div>
                <div className="text-sm text-zinc-600 dark:text-zinc-300">
                  Your results are saved, your review schedule is updated and upcoming days have been adapted to your progress.
                  Day {t.next_day} starts automatically tomorrow.
                </div>
              </div>
              <ConfidencePicker value={conf} label="How confident did you feel speaking English today? (self-report)"
                onChange={(v) => { setConf(v); void api.post('/api/today/confidence', { value: v }) }} />
              {t.allow_early && (
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <Button variant="secondary" onClick={() => startNext.run()} loading={startNext.busy}>Start Day {t.next_day} now</Button>
                  <span className="text-xs text-zinc-500">Optional — one day at a time works best for spaced repetition.</span>
                </div>
              )}
              <ErrorBox error={startNext.error} />
            </div>
          </div>
        </Card>
      )}

      {t.state === 'program_complete' && (
        <Card>
          <div className="text-lg font-semibold">You completed all 90 days.</div>
          <p className="mt-1 text-sm text-zinc-500">Compare your Day 1 baseline with your Day 90 final assessment.</p>
          <Button className="mt-4" onClick={() => nav('/assessments')}>View assessment comparison</Button>
        </Card>
      )}

      {lesson && t.state === 'active' && (
        <>
          <Card className="overflow-hidden p-0">
            <div className="grid gap-0 md:grid-cols-[1fr_auto]">
              <div className="p-6">
                <div className="label">Up next</div>
                {nextTask ? (
                  <>
                    <div className="mt-2 flex items-center gap-3">
                      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-900/40 dark:text-brand-300">{ICONS[nextTask.type]}</div>
                      <div>
                        <div className="text-xl font-semibold">{nextTask.title}</div>
                        <div className="text-sm text-zinc-500">{nextTask.subtitle || 'Preparing…'} · ~{MINUTES[nextTask.type]} min</div>
                      </div>
                    </div>
                    <Button className="mt-5" size="lg" onClick={() => nav(`/task/${nextTask.id}`)} disabled={nextTask.generation !== 'ready'}>
                      {nextTask.generation === 'pending' ? <><Loader2 className="h-4 w-4 animate-spin" /> Preparing…</>
                        : nextTask.status === 'in_progress' ? <>Continue <ArrowRight className="h-4 w-4" /></>
                        : <>Start <PlayCircle className="h-4 w-4" /></>}
                    </Button>
                  </>
                ) : <div className="mt-2 text-zinc-500">All tasks done.</div>}
              </div>
              <div className="flex flex-col items-center justify-center gap-2 border-t border-zinc-100 bg-zinc-50/60 p-6 dark:border-zinc-800 dark:bg-zinc-900/60 md:border-l md:border-t-0">
                <ScoreRing value={lesson.total ? (100 * lesson.completed) / lesson.total : 0} label="done" />
                <div className="text-sm text-zinc-500">{lesson.completed} of {lesson.total} tasks</div>
              </div>
            </div>
          </Card>

          {lesson.adaptation_note && (
            <InfoBox><span className="font-medium">Adapted for you: </span>{lesson.adaptation_note}</InfoBox>
          )}

          <div>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">Today's training</h2>
              {lesson.generating && <span className="flex items-center gap-1.5 text-xs text-zinc-500"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Generating exercises…</span>}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {lesson.tasks.map((task: any) => (
                <div key={task.id} className={clsx('card flex items-center gap-4 p-4 transition-colors', task.generation === 'ready' && 'hover:border-brand-300 dark:hover:border-brand-700', task.id === lesson.next_task_id && 'ring-2 ring-brand-500/30')}>
                  <div className={clsx('flex h-10 w-10 shrink-0 items-center justify-center rounded-xl',
                    task.status === 'completed' ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-900/30' : 'bg-zinc-100 text-zinc-500 dark:bg-zinc-800')}>
                    {task.status === 'completed' ? <CheckCircle2 className="h-5 w-5" /> : ICONS[task.type]}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-medium">{task.title}</span>
                      {task.status === 'in_progress' && <Badge tone="amber">In progress</Badge>}
                      {task.status === 'completed' && task.score != null && <Badge tone="green">{Math.round(task.score)}</Badge>}
                    </div>
                    <div className="truncate text-sm text-zinc-500">
                      {task.generation === 'pending' ? 'Preparing…' : task.generation === 'error' ? 'Could not be prepared' : task.subtitle}
                    </div>
                    {task.generation === 'error' && (
                      <div className="mt-1 flex items-center gap-2 text-xs text-red-600"><TriangleAlert className="h-3.5 w-3.5" /><span className="truncate" title={task.generation_error}>{task.generation_error}</span></div>
                    )}
                  </div>
                  {task.generation === 'ready' ? (
                    <Link to={`/task/${task.id}`} className="rounded-lg p-2 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 dark:hover:bg-zinc-800" aria-label={`Open ${task.title}`}>
                      <ArrowRight className="h-5 w-5" />
                    </Link>
                  ) : task.generation === 'error' ? (
                    <Button size="sm" variant="secondary" onClick={() => retry.run(task.id)} loading={retry.busy}><RefreshCw className="h-3.5 w-3.5" /> Retry</Button>
                  ) : <CircleDashed className="h-5 w-5 animate-spin text-zinc-300" />}
                </div>
              ))}
            </div>
            <ErrorBox error={retry.error} className="mt-3" />
          </div>
        </>
      )}

      {d && (
        <div>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Your progress</h2>
            <Link to="/progress" className="text-sm text-brand-600 hover:underline dark:text-brand-300">Full analytics →</Link>
          </div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Overall English score" value={fmt(d.assessed.latest?.overall)} icon={<Sparkles className="h-4 w-4" />}
              sub={d.assessed.latest ? `From Day ${d.assessed.latest.day} assessment` : 'After your first assessment'} />
            <Stat label="Speaking time" value={`${fmt(d.practice.speaking_minutes, 1)} min`} icon={<Clock className="h-4 w-4" />} sub={`${d.practice.speaking_sessions} sessions`} />
            <Stat label="Words learned" value={d.practice.vocabulary.total} sub={`${d.practice.vocabulary.known} mastered · ${d.practice.vocabulary.due} due`} />
            <Stat label="Fillers / minute" value={fmt(d.practice.fillers_per_minute, 1)} sub="Lower is better" />
            <Stat label="Spelling accuracy" value={fmt(d.practice.spelling_accuracy, 0, '%')} sub="First attempts" />
            <Stat label="Speaking rate" value={fmt(d.practice.average_wpm, 0)} sub="words per minute" />
            <Stat label="Grammar accuracy" value={fmt(d.practice.grammar_accuracy, 0, '%')} />
            <Stat label="Listening accuracy" value={fmt(d.practice.listening_accuracy, 0, '%')} />
          </div>
          {lesson && <Progress className="mt-4" value={(100 * lesson.day) / 90} />}
          {lesson && <div className="mt-1 text-xs text-zinc-500">Day {lesson.day} of 90 · {t.streak.longest} day longest streak · {t.streak.active_days} active days</div>}
        </div>
      )}
    </div>
  )
}

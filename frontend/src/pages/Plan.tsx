import { CheckCircle2, ClipboardCheck, Target } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorBox, Loading, PageHeader, Segmented, clsx } from '../components/ui'
import { useApi } from '../lib/hooks'
import { SKILL_LABELS } from '../lib/skills'

export default function Plan() {
  const plan = useApi<any>('/api/plan')
  const [phase, setPhase] = useState<'1' | '2' | '3'>('1')
  const [open, setOpen] = useState<number | null>(null)
  if (plan.loading) return <Loading />
  if (plan.error)
    return plan.error.includes('No plan')
      ? <EmptyState title="Your plan appears after the baseline assessment"><Link className="text-brand-600 underline" to="/welcome">Start the assessment</Link></EmptyState>
      : <ErrorBox error={plan.error} onRetry={() => plan.reload()} />
  const p = plan.data
  const ph = p.phases.find((x: any) => String(x.number) === phase)
  const days = p.days.filter((d: any) => String(d.phase) === phase)
  const weights = Object.entries(p.focus_weights as Record<string, number>).sort((a, b) => b[1] - a[1])
  const sel = p.days.find((d: any) => d.day === open)

  return (
    <div className="space-y-6">
      <PageHeader title="Your 90-day plan" subtitle={`Created ${new Date(p.created_at).toLocaleDateString()} from your baseline assessment · adapts as you progress`} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="label">Strategy</div>
          <p className="mt-2 leading-relaxed text-zinc-700 dark:text-zinc-300">{p.summary}</p>
          {p.priorities?.length > 0 && (
            <div className="mt-4 space-y-2">
              <div className="label">Priorities</div>
              {p.priorities.map((pr: any, i: number) => (
                <div key={i} className="flex items-start gap-3 rounded-xl bg-zinc-50 p-3 text-sm dark:bg-zinc-800/50">
                  <Target className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                  <div><span className="font-medium">{SKILL_LABELS[pr.skill] || pr.skill}:</span> {pr.weakness}
                    <div className="text-zinc-500">Target: {pr.success_measure}</div></div>
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card>
          <div className="label">Practice emphasis</div>
          <div className="mt-1 text-xs text-zinc-500">Higher = more daily practice. Recomputed after every day and assessment.</div>
          <div className="mt-3 space-y-2">
            {weights.map(([k, w]) => (
              <div key={k} className="text-sm">
                <div className="flex justify-between"><span>{SKILL_LABELS[k] || k}</span><span className="tabular-nums text-zinc-500">×{w.toFixed(2)}</span></div>
                <div className="mt-1 h-1.5 rounded-full bg-zinc-100 dark:bg-zinc-800"><div className="h-full rounded-full bg-brand-500" style={{ width: `${(w / 2) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented value={phase} onChange={setPhase} options={p.phases.map((x: any) => ({ value: String(x.number) as '1', label: `${x.number}. ${x.name}` }))} />
        <div className="text-sm text-zinc-500">Days {ph.start_day}–{ph.end_day}</div>
      </div>
      <Card>
        <div className="flex flex-wrap gap-2">{ph.objectives.map((o: string) => <Badge key={o} tone="brand">{o}</Badge>)}</div>
        {ph.personal_focus && <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-300">{ph.personal_focus}</p>}
      </Card>

      <div className="grid grid-cols-5 gap-2 sm:grid-cols-6 md:grid-cols-10">
        {days.map((d: any) => (
          <button key={d.day} onClick={() => setOpen(open === d.day ? null : d.day)}
            className={clsx('relative flex aspect-square flex-col items-center justify-center rounded-xl border text-sm transition-colors',
              d.status === 'completed' ? 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300'
                : d.status === 'active' ? 'border-brand-400 bg-brand-50 font-semibold text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
                : 'border-zinc-200 bg-white hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:bg-zinc-800',
              open === d.day && 'ring-2 ring-brand-500')}
            aria-label={`Day ${d.day}${d.assessment_kind ? ', assessment' : ''}, ${d.status}`}>
            <span className="tabular-nums">{d.day}</span>
            {d.assessment_kind && <ClipboardCheck className="absolute right-1 top-1 h-3 w-3 text-violet-500" />}
            {d.status === 'completed' && <CheckCircle2 className="h-3 w-3" />}
          </button>
        ))}
      </div>

      {sel && (
        <Card>
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-lg font-semibold">Day {sel.day}</div>
            <Badge>{sel.status}</Badge>
            {sel.assessment_kind && <Badge tone="violet">{sel.assessment_kind} assessment</Badge>}
            {sel.assessment_id && <Link to={`/assessment/${sel.assessment_id}/report`} className="text-sm text-brand-600 underline">report</Link>}
          </div>
          <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            {[
              ['Speaking topic', `${sel.speaking_topic} · ${Math.round(sel.speaking_seconds / 60 * 10) / 10} min`],
              ['Conversation', sel.conversation], ['Vocabulary theme', sel.vocab_theme],
              ['Pronunciation focus', sel.pronunciation_focus], ['Grammar focus', sel.grammar_focus],
              ['Daily amounts', sel.emphasis ? `${sel.emphasis.vocab_new} new words · ${sel.emphasis.spelling_items} spelling · ${sel.emphasis.grammar_items} grammar · ${sel.emphasis.pronunciation_targets} pronunciation targets` : '—'],
            ].map(([k, v]) => (
              <div key={k}><dt className="text-zinc-500">{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
          {sel.adaptation_note && <p className="mt-3 text-sm text-zinc-500">Adaptation: {sel.adaptation_note}</p>}
        </Card>
      )}
    </div>
  )
}

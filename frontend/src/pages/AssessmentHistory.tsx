import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../components/assessment/shared'
import { Badge, Button, Card, EmptyState, ErrorBox, Loading, PageHeader, Spinner } from '../components/ui'
import { ChangeCell, ComparisonBlock } from './AssessmentReport'
import { useApi } from '../lib/hooks'

interface Row { id: number; kind: string; form: string; day: number; status: string; completed_at: string | null; overall: number | null }

const KIND: Record<string, string> = { baseline: 'Baseline', weekly: 'Weekly check', phase: 'Phase checkpoint', midphase: 'Mid-phase check', advanced: 'Advanced check', final: 'Final assessment' }
const STATUS: Record<string, ['green' | 'amber' | 'blue' | 'zinc', string]> = {
  completed: ['green', 'Completed'], in_progress: ['amber', 'In progress'], scoring: ['blue', 'Scoring'],
}

export default function AssessmentHistory() {
  const list = useApi<Row[]>('/api/assessments')
  const rows = list.data || []
  const done = rows.filter((r) => r.status === 'completed')
  const [before, setBefore] = useState<number | null>(null)
  const [after, setAfter] = useState<number | null>(null)
  useEffect(() => {
    if (done.length >= 2 && before === null && after === null) {
      const base = done.find((r) => r.kind === 'baseline') || done[0]
      const last = [...done].reverse().find((r) => r.id !== base.id)!
      setBefore(base.id)
      setAfter(last.id)
    }
  }, [done, before, after])

  const cmp = useApi<any>(before && after && before !== after ? `/api/assessments/compare?before=${before}&after=${after}&explain=true` : null)

  if (list.loading) return <Loading />
  if (list.error) return <ErrorBox error={list.error} onRetry={() => void list.reload()} />

  const chart = (cmp.data?.skills || []).map((s: any) => ({ skill: s.label, Before: s.before, After: s.after }))
  const opt = (r: Row) => `Day ${r.day} · ${KIND[r.kind] || r.kind}${r.overall != null ? ` · ${Math.round(r.overall)}` : ''}`

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="Assessments" subtitle="Check your progress with the same skills measured again and again over 90 days." />

      <Card className="mb-6 p-5 text-sm text-zinc-600 dark:text-zinc-300">
        <b>Schedule:</b> Day 1 baseline · Days 7, 14 and 21 weekly checks · Day 30 phase check · Day 45 mid-phase · Day 60 phase check · Day 75 advanced check · Day 90 final assessment. Baseline, phase (30, 60) and final assessments use the full form; the others use a shorter one.
      </Card>

      {rows.length === 0 ? (
        <EmptyState title="No assessments yet">Start with your baseline on the <Link to="/welcome" className="text-brand-600 underline">welcome page</Link>.</EmptyState>
      ) : (
        <Card className="mb-8 divide-y divide-zinc-100 p-0 dark:divide-zinc-800">
          {rows.map((r) => {
            const [tone, text] = STATUS[r.status] || ['zinc', r.status]
            return (
              <div key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="min-w-0 flex-1">
                  <div className="font-medium">Day {r.day} — {KIND[r.kind] || r.kind}</div>
                  <div className="text-xs text-zinc-500">{r.form === 'full' ? 'Full form' : 'Short form'}{r.completed_at ? ` · ${new Date(r.completed_at).toLocaleDateString()}` : ''}</div>
                </div>
                <Badge tone={tone}>{text}</Badge>
                <div className="w-12 text-right text-lg font-semibold tabular-nums">{fmt(r.overall)}</div>
                {r.status === 'completed' ? (
                  <Link to={`/assessment/${r.id}/report`}><Button size="sm" variant="secondary">View report</Button></Link>
                ) : (
                  <Link to={`/assessment/${r.id}`}><Button size="sm">{r.status === 'scoring' ? 'View progress' : 'Resume'}</Button></Link>
                )}
              </div>
            )
          })}
        </Card>
      )}

      <h2 className="mb-3 text-lg font-semibold">Compare</h2>
      {done.length < 2 ? (
        <EmptyState title="Comparison unlocks after your second assessment">Complete a checkpoint to see before and after scores side by side.</EmptyState>
      ) : (
        <Card className="p-6">
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <select aria-label="Before" className="input w-auto" value={before ?? ''} onChange={(e) => setBefore(Number(e.target.value))}>
              {done.map((r) => <option key={r.id} value={r.id}>{opt(r)}</option>)}
            </select>
            <span className="text-zinc-400">→</span>
            <select aria-label="After" className="input w-auto" value={after ?? ''} onChange={(e) => setAfter(Number(e.target.value))}>
              {done.map((r) => <option key={r.id} value={r.id}>{opt(r)}</option>)}
            </select>
          </div>
          {before === after ? (
            <div className="text-sm text-zinc-500">Pick two different assessments.</div>
          ) : cmp.loading ? (
            <Spinner label="Comparing (the AI explanation can take a few seconds)…" />
          ) : cmp.error ? (
            <ErrorBox error={cmp.error} onRetry={() => void cmp.reload()} />
          ) : cmp.data ? (
            <>
              <div className="mb-4 flex items-baseline gap-3">
                <span className="text-sm text-zinc-500">Overall</span>
                <span className="text-2xl font-semibold tabular-nums">{fmt(cmp.data.overall_before)} → {fmt(cmp.data.overall_after)}</span>
                <ChangeCell v={cmp.data.overall_change} />
              </div>
              <div className="mb-6 h-80" aria-label="Before and after bar chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chart} margin={{ left: -20, bottom: 40 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#a1a1aa" strokeOpacity={0.3} />
                    <XAxis dataKey="skill" tick={{ fontSize: 10, fill: '#71717a' }} interval={0} angle={-30} textAnchor="end" height={60} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#71717a' }} />
                    <Tooltip />
                    <Legend verticalAlign="top" />
                    <Bar dataKey="Before" fill="#a5b4fc" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="After" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <ComparisonBlock cmp={cmp.data} />
            </>
          ) : null}
        </Card>
      )}
    </div>
  )
}

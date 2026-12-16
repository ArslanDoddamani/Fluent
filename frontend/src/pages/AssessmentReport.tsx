import { AlertTriangle, ArrowDown, ArrowRight, ArrowUp, Minus } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { SkillRadar } from '../components/charts'
import { SKILL_SHORT } from '../lib/skills'
import { evidenceText, fmt, label, SKILLS } from '../components/assessment/shared'
import { Badge, BasisBadge, Button, Card, ErrorBox, InfoBox, Loading, PageHeader, ScoreRing, scoreTone, Stat } from '../components/ui'
import { useApi } from '../lib/hooks'

export function Section({ title, children, hint }: { title: string; children: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <Card className="mb-5 p-6">
      <h2 className="text-base font-semibold">{title}</h2>
      {hint && <div className="mt-1 text-sm text-zinc-500">{hint}</div>}
      <div className="mt-4">{children}</div>
    </Card>
  )
}

export function ChangeCell({ v }: { v: number | null | undefined }) {
  if (v == null) return <span className="text-zinc-400">—</span>
  const Icon = v > 0.5 ? ArrowUp : v < -0.5 ? ArrowDown : Minus
  const c = v > 0.5 ? 'text-emerald-600' : v < -0.5 ? 'text-red-600' : 'text-zinc-500'
  return <span className={`inline-flex items-center gap-1 font-medium tabular-nums ${c}`}><Icon className="h-3.5 w-3.5" /> {v > 0 ? '+' : ''}{v.toFixed(1)}</span>
}

function List({ items, empty = 'Nothing to show.' }: { items: React.ReactNode[]; empty?: string }) {
  return items.length ? <ul className="list-disc space-y-1.5 pl-5 text-sm">{items.map((x, i) => <li key={i}>{x}</li>)}</ul> : <div className="text-sm text-zinc-500">{empty}</div>
}

export default function AssessmentReport() {
  const { id } = useParams()
  const { data, error, loading, reload } = useApi<any>(`/api/assessments/${id}`)
  if (loading) return <Loading label="Loading your report…" />
  if (error) return <ErrorBox error={error} onRetry={() => void reload()} />
  if (!data) return null
  const r = data.report
  if (data.status !== 'completed' || !r || r.error)
    return (
      <div className="mx-auto max-w-xl">
        <InfoBox tone="amber">This assessment isn't finished yet. {r?.error}</InfoBox>
        <Link to={`/assessment/${id}`}><Button className="mt-4">Go to the assessment</Button></Link>
      </div>
    )

  const skills: Record<string, any> = r.skills || {}
  const baseline = data.kind === 'baseline'
  const cmp = r.comparison
  const f = r.fillers || {}
  const pronAudio = r.pronunciation_basis === 'audio'

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader
        title={baseline ? 'Your baseline report' : `Day ${data.scheduled_day} checkpoint report`}
        subtitle={`${data.form === 'full' ? 'Full' : 'Short'} assessment · completed ${data.completed_at ? new Date(data.completed_at).toLocaleDateString() : ''}`}
        actions={<Link to="/assessments"><Button variant="secondary" size="sm">All assessments</Button></Link>}
      />

      {(r.warnings || []).length > 0 && (
        <div className="mb-5 space-y-2">
          {r.warnings.map((w: string, i: number) => (
            <InfoBox key={i} tone="amber"><b>Heads up:</b> {w}</InfoBox>
          ))}
        </div>
      )}

      <div className="mb-5 grid gap-5 md:grid-cols-2">
        <Card className="flex items-center gap-5 p-6">
          <ScoreRing value={r.overall} size={112} label="overall" />
          <div className="text-sm text-zinc-500">
            <div className="font-medium text-zinc-900 dark:text-zinc-100">Overall score</div>
            Average of the skills with enough evidence. Unscored skills are left out, never guessed.
          </div>
        </Card>
        <Card className="grid gap-4 p-6 sm:grid-cols-2">
          <div>
            <div className="label mb-1.5">Strongest</div>
            <div className="flex flex-wrap gap-1.5">{(r.strongest || []).map((k: string) => <Badge key={k} tone="green">{label(k)}</Badge>)}</div>
          </div>
          <div>
            <div className="label mb-1.5">Focus first</div>
            <div className="flex flex-wrap gap-1.5">{(r.weakest || []).map((k: string) => <Badge key={k} tone="amber">{label(k)}</Badge>)}</div>
          </div>
        </Card>
      </div>

      <Section title="Skills">
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="h-72" aria-label="Radar chart of skill scores">
            <SkillRadar height={288} data={SKILLS.map((k) => ({ label: SKILL_SHORT[k], baseline: null, latest: r.skills?.[k]?.score ?? null }))} />
          </div>
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {SKILLS.map((k) => {
              const s = skills[k]
              return (
                <li key={k} className="py-2.5">
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-sm font-medium">{label(k)}</span>
                    <span className="flex items-center gap-2">
                      <BasisBadge basis={s?.basis} />
                      <Badge tone={scoreTone(s?.score)} className="min-w-10 justify-center tabular-nums">{fmt(s?.score)}</Badge>
                    </span>
                  </div>
                  {s?.evidence && <div className="mt-0.5 text-xs text-zinc-500">{evidenceText(s.evidence)}</div>}
                  {s?.evidence?.note && <div className="mt-0.5 text-xs text-amber-700 dark:text-amber-400">{s.evidence.note}</div>}
                </li>
              )
            })}
          </ul>
        </div>
        <div className="mt-5 grid gap-2 rounded-xl bg-zinc-50 p-4 text-xs text-zinc-600 dark:bg-zinc-800/50 dark:text-zinc-300 sm:grid-cols-2">
          <div><BasisBadge basis="objective" /> Measured exactly: correct answers, recording length, detected counts.</div>
          <div><BasisBadge basis="ai_estimate" /> Rated by an AI model using a fixed rubric; treat as an informed estimate.</div>
          <div><BasisBadge basis="mixed" /> A weighted combination of measured results and an AI rubric.</div>
          <div><BasisBadge basis="unavailable" /> Not enough evidence, so no score was made up.</div>
        </div>
      </Section>

      {cmp && (
        <Section title={`Progress since your baseline (Day ${cmp.before_day} → Day ${cmp.after_day})`}>
          <ComparisonBlock cmp={cmp} />
        </Section>
      )}

      <Section title="Speaking" hint="Based on the transcripts of your spontaneous speaking and professional answers.">
        <div className="mb-5 grid gap-3 sm:grid-cols-3">
          <Stat label="Filler words" value={f.total ?? '—'} sub={f.speaking_minutes ? `in ${f.speaking_minutes} min of speech` : undefined} />
          <Stat label="Fillers / minute" value={f.per_minute ?? '—'} />
          <Stat label="Self-rated confidence" value={r.self_confidence_avg != null ? `${r.self_confidence_avg} / 5` : '—'} />
        </div>
        {(f.top || []).length > 0 && (
          <table className="mb-5 w-full max-w-sm text-sm">
            <thead><tr className="text-left text-xs text-zinc-500"><th className="pb-1 font-medium">Filler</th><th className="pb-1 text-right font-medium">Count</th></tr></thead>
            <tbody>{f.top.map(([w, n]: [string, number]) => <tr key={w} className="border-t border-zinc-100 dark:border-zinc-800"><td className="py-1.5">“{w}”</td><td className="py-1.5 text-right tabular-nums">{n}</td></tr>)}</tbody>
          </table>
        )}
        <div className="grid gap-5 md:grid-cols-2">
          <div>
            <div className="label mb-2">Strengths</div>
            <List items={uniq((r.speaking_feedback || []).flatMap((x: any) => x.strengths || []))} empty="No AI feedback available." />
          </div>
          <div>
            <div className="label mb-2">To improve</div>
            <List items={uniq((r.speaking_feedback || []).flatMap((x: any) => x.improvements || []))} empty="No AI feedback available." />
          </div>
        </div>
      </Section>

      <Section title="Grammar">
        <div className="label mb-2">Most frequent issues</div>
        {(r.frequent_grammar_issues || []).length ? (
          <div className="mb-5 flex flex-wrap gap-2">{r.frequent_grammar_issues.map((g: any) => <Badge key={g.category} tone="amber">{g.category.replace(/_/g, ' ')} · {g.count}</Badge>)}</div>
        ) : <div className="mb-5 text-sm text-zinc-500">No recurring issues detected.</div>}
        {(r.grammar_examples || []).length > 0 && (
          <>
            <div className="label mb-2">From your speaking</div>
            <ul className="mb-5 space-y-3">
              {r.grammar_examples.map((g: any, i: number) => (
                <li key={i} className="rounded-xl bg-zinc-50 p-3 text-sm dark:bg-zinc-800/50">
                  <span className="text-red-600 line-through decoration-red-300">{g.original}</span> <ArrowRight className="mx-1 inline h-3.5 w-3.5 text-zinc-400" /> <span className="font-medium text-emerald-700 dark:text-emerald-400">{g.corrected}</span>
                  {g.explanation && <div className="mt-1 text-xs text-zinc-500">{g.explanation}</div>}
                </li>
              ))}
            </ul>
          </>
        )}
        <div className="label mb-2">Grammar test mistakes</div>
        {(r.grammar_test_mistakes || []).length ? (
          <ul className="space-y-3">
            {r.grammar_test_mistakes.map((g: any, i: number) => (
              <li key={i} className="text-sm">
                <div className="font-medium">{g.prompt}</div>
                <div className="text-xs text-zinc-500">You: <span className="text-red-600">{g.your_answer ?? '—'}</span> · Correct: <span className="text-emerald-700 dark:text-emerald-400">{g.correct}</span></div>
                {g.explanation && <div className="text-xs text-zinc-500">{g.explanation}</div>}
              </li>
            ))}
          </ul>
        ) : <div className="text-sm text-zinc-500">No mistakes in the grammar test.</div>}
      </Section>

      <div className="grid gap-5 md:grid-cols-2">
        <Section title="Spelling mistakes">
          {(r.spelling_mistakes || []).length ? (
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-zinc-500"><th className="pb-1 font-medium">You wrote</th><th className="pb-1 font-medium">Correct</th></tr></thead>
              <tbody>{r.spelling_mistakes.map((m: any, i: number) => <tr key={i} className="border-t border-zinc-100 dark:border-zinc-800"><td className="py-1.5 text-red-600">{m.attempt || '—'}</td><td className="py-1.5 font-medium">{m.word}</td></tr>)}</tbody>
            </table>
          ) : <div className="text-sm text-zinc-500">No spelling mistakes.</div>}
        </Section>
        <Section title="Vocabulary gaps">
          {(r.vocabulary_gaps || []).length ? <div className="flex flex-wrap gap-2">{r.vocabulary_gaps.map((w: string) => <Badge key={w} tone="blue">{w}</Badge>)}</div> : <div className="text-sm text-zinc-500">No gaps found.</div>}
          <div className="mt-3 text-xs text-zinc-500">These words are added to your review queue.</div>
        </Section>
      </div>

      <Section title="Pronunciation">
        {pronAudio ? (
          <div className="mb-3 flex items-center gap-2 text-sm"><BasisBadge basis="audio" /> An audio-capable AI model listened to your recordings.</div>
        ) : (
          <InfoBox tone="amber" className="mb-4">
            <b>Transcript only.</b> The configured model was not verified to accept audio, so there was <b>no audio-level pronunciation analysis</b>. Words below only show where a speech recogniser did not understand you; no pronunciation score was invented.
          </InfoBox>
        )}
        {(r.pronunciation_weaknesses || []).length ? (
          <ul className="space-y-2 text-sm">
            {r.pronunciation_weaknesses.map((w: any, i: number) => (
              <li key={i}><b>{w.word}</b>{w.heard_as ? <> — heard as “{w.heard_as}”</> : null}{w.issue ? <span className="text-zinc-500">. {w.issue}</span> : null}{w.tip ? <div className="text-xs text-zinc-500">Tip: {w.tip}</div> : null}</li>
            ))}
          </ul>
        ) : <div className="text-sm text-zinc-500">No specific words flagged.</div>}
      </Section>

      <Section title="Listening mistakes">
        {(r.listening_mistakes || []).length ? (
          <ul className="space-y-2 text-sm">
            {r.listening_mistakes.map((m: any, i: number) => <li key={i}><b>{m.question}</b><div className="text-xs text-zinc-500">Correct: {m.correct} · {m.type}</div></li>)}
          </ul>
        ) : <div className="text-sm text-zinc-500">No listening mistakes.</div>}
      </Section>

      {baseline ? (
        <Card className="p-6 text-center">
          <h2 className="text-lg font-semibold">Your plan is ready</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-zinc-500">We built a 90-day plan around the areas above: {(r.focus_areas || []).join(', ') || 'your results'}.</p>
          <div className="mt-4 flex flex-wrap justify-center gap-3">
            <Link to="/plan"><Button size="lg" variant="secondary">See my 90-day plan</Button></Link>
            <Link to="/"><Button size="lg">Start Day 1</Button></Link>
          </div>
        </Card>
      ) : (
        <div className="flex justify-end"><Link to="/"><Button>Back to today</Button></Link></div>
      )}
    </div>
  )
}

const uniq = (xs: string[]) => [...new Set(xs)]

export function ComparisonBlock({ cmp }: { cmp: any }) {
  const ex = cmp.explanation
  return (
    <div>
      {cmp.note && <InfoBox tone="amber" className="mb-4">{cmp.note}</InfoBox>}
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-zinc-500"><th className="pb-2 font-medium">Skill</th><th className="pb-2 text-right font-medium">Before</th><th className="pb-2 text-right font-medium">After</th><th className="pb-2 text-right font-medium">Change</th></tr></thead>
        <tbody>
          {(cmp.skills || []).map((s: any) => (
            <tr key={s.skill} className="border-t border-zinc-100 dark:border-zinc-800">
              <td className="py-2">{s.label}</td>
              <td className="py-2 text-right tabular-nums">{fmt(s.before)}</td>
              <td className="py-2 text-right tabular-nums">{fmt(s.after)}</td>
              <td className="py-2 text-right"><ChangeCell v={s.change} /></td>
            </tr>
          ))}
          <tr className="border-t-2 border-zinc-200 font-semibold dark:border-zinc-700">
            <td className="py-2">Overall</td>
            <td className="py-2 text-right tabular-nums">{fmt(cmp.overall_before)}</td>
            <td className="py-2 text-right tabular-nums">{fmt(cmp.overall_after)}</td>
            <td className="py-2 text-right"><ChangeCell v={cmp.overall_change} /></td>
          </tr>
        </tbody>
      </table>
      {ex && (
        <div className="mt-5 space-y-3 rounded-xl bg-brand-50 p-4 text-sm dark:bg-brand-900/20">
          <div className="font-medium">{ex.headline}</div>
          <ul className="space-y-1.5">{(ex.changes || []).map((c: any, i: number) => <li key={i}><b>{label(c.skill)}:</b> {c.explanation}</li>)}</ul>
          {(ex.recommendations || []).length > 0 && (<><div className="label">Recommendations</div><List items={ex.recommendations} /></>)}
          <div className="text-xs text-zinc-500">Scores are computed by fixed rules; the AI only explains the changes.</div>
        </div>
      )}
      {cmp.explanation_error && (
        <div className="mt-4 flex items-start gap-2 text-sm text-amber-700"><AlertTriangle className="mt-0.5 h-4 w-4" /> The AI explanation could not be generated ({cmp.explanation_error}). The scores above are unaffected.</div>
      )}
    </div>
  )
}

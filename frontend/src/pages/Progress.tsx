import { Link } from 'react-router-dom'
import { ChartCard, SkillRadar, Sparkline } from '../components/charts'
import { BasisBadge, Card, EmptyState, ErrorBox, InfoBox, Loading, PageHeader, ScoreRing, Stat, clsx } from '../components/ui'
import { useApi } from '../lib/hooks'
import { SKILLS, SKILL_LABELS, SKILL_SHORT, fmt } from '../lib/skills'

export default function Progress() {
  const dash = useApi<any>('/api/progress/dashboard')
  const ts = useApi<any>('/api/progress/timeseries')
  if (dash.loading || ts.loading) return <Loading />
  if (dash.error || ts.error) return <ErrorBox error={dash.error || ts.error} onRetry={() => { dash.reload(); ts.reload() }} />
  const d = dash.data
  const t = ts.data
  const latest = d.assessed.latest
  const base = d.assessed.baseline
  const radar = SKILLS.map((s) => ({ label: SKILL_SHORT[s], baseline: base?.skills[s]?.score ?? null, latest: latest?.skills[s]?.score ?? null }))
  const hist = t.assessments.map((a: any) => ({ ...a, label: `D${a.day}` }))
  const sessions = t.speaking.map((s: any, i: number) => ({ ...s, n: i + 1, minutes: Math.round((s.duration_seconds / 60) * 10) / 10 }))

  return (
    <div className="space-y-6">
      <PageHeader title="Progress" subtitle={`Day ${d.current_day} of 90`} />
      <InfoBox>{d.note}</InfoBox>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="flex flex-col items-center justify-center gap-3">
          <ScoreRing value={latest?.overall} size={128} label="overall" />
          <div className="text-center text-sm text-zinc-500">
            {latest ? <>From the Day {latest.day} assessment{base && base.assessment_id !== latest.assessment_id && base.overall != null && latest.overall != null
              ? <> · <span className={latest.overall >= base.overall ? 'text-emerald-600' : 'text-red-600'}>{latest.overall >= base.overall ? '+' : ''}{(latest.overall - base.overall).toFixed(1)}</span> since baseline</> : null}</> : 'Complete an assessment to get scores'}
          </div>
          <Link to="/assessments" className="text-sm text-brand-600 hover:underline dark:text-brand-300">Assessment history →</Link>
        </Card>
        <Card className="lg:col-span-2">
          <div className="font-medium">Skill profile</div>
          <div className="text-xs text-zinc-500">{base && latest && base.assessment_id !== latest.assessment_id ? 'Baseline vs latest assessment' : 'Latest assessment'}</div>
          {latest ? <SkillRadar data={radar} /> : <EmptyState title="No assessment yet" />}
        </Card>
      </div>

      {latest && (
        <div>
          <h2 className="mb-3 font-semibold">Skill scores</h2>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {SKILLS.map((s) => {
              const v = latest.skills[s]
              const b = base?.skills[s]?.score
              const change = v?.score != null && b != null && base.assessment_id !== latest.assessment_id ? v.score - b : null
              return (
                <Card key={s} className="p-3">
                  <div className="text-xs text-zinc-500">{SKILL_LABELS[s]}</div>
                  <div className="mt-1 flex items-baseline gap-2">
                    <span className="text-xl font-semibold tabular-nums">{fmt(v?.score)}</span>
                    {change != null && <span className={clsx('text-xs tabular-nums', change >= 0 ? 'text-emerald-600' : 'text-red-600')}>{change >= 0 ? '▲' : '▼'} {Math.abs(change).toFixed(0)}</span>}
                  </div>
                  <div className="mt-1"><BasisBadge basis={v?.basis} /></div>
                  {hist.length > 1 && <Sparkline data={hist} k={s} />}
                </Card>
              )
            })}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Speaking minutes" value={fmt(d.practice.speaking_minutes, 1)} sub={`${d.practice.speaking_sessions} recordings`} />
        <Stat label="Vocabulary" value={d.practice.vocabulary.total} sub={`${d.practice.vocabulary.known} mastered · recall ${fmt(d.practice.vocabulary.recall_rate, 0, '%')}`} />
        <Stat label="Spelling accuracy" value={fmt(d.practice.spelling_accuracy, 0, '%')} sub={`${d.practice.spelling_attempts} first attempts`} />
        {d.practice.accent_goal !== 'clarity'
          ? <Stat label={d.practice.accent_goal === 'en-US' ? 'American accent match' : 'British accent match'} value={fmt(d.practice.target_accent_match_avg, 0)} sub={`Clarity: ${fmt(d.practice.pronunciation_audio_avg, 0)} (scored separately)`} />
          : <Stat label="Pronunciation (audio)" value={fmt(d.practice.pronunciation_audio_avg, 0)} sub="Practice average, audio-analysed only" />}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Overall score by assessment" subtitle="Evidence-based: changes only at assessments" data={hist} x="label" series={[{ key: 'overall', name: 'Overall' }]} yDomain={[0, 100]} empty="Appears after your assessments." />
        <ChartCard title="Filler words per minute" subtitle="Each speaking recording · lower is better" data={sessions} x="n" xLabel={(n) => `#${n}`} series={[{ key: 'fillers_per_minute', name: 'Fillers/min' }]} />
        <ChartCard title="Speaking rate" subtitle="Words per minute (comfortable range ≈ 110–160)" data={sessions} x="n" xLabel={(n) => `#${n}`} series={[{ key: 'wpm', name: 'WPM' }]} />
        <ChartCard title="Speaking duration" subtitle="Minutes per recording" data={sessions} x="n" kind="bar" xLabel={(n) => `#${n}`} series={[{ key: 'minutes', name: 'Minutes' }]} unit=" min" />
        <ChartCard title="Spelling accuracy" subtitle="First-attempt accuracy by learning day" data={t.spelling_by_day} x="day" xLabel={(v) => `Day ${v}`} series={[{ key: 'accuracy', name: 'Accuracy' }]} unit="%" yDomain={[0, 100]} />
        <ChartCard title="Vocabulary retention" subtitle="Recall accuracy in reviews by learning day" data={t.vocab_recall_by_day} x="day" xLabel={(v) => `Day ${v}`} series={[{ key: 'recall', name: 'Recall' }]} unit="%" yDomain={[0, 100]} />
        {d.practice.accent_goal !== 'clarity' && (
          <ChartCard title={d.practice.accent_goal === 'en-US' ? 'American accent match' : 'British accent match'} subtitle="Daily average of pronunciation recordings (0–100)"
            data={t.accent_match_by_date} x="date" xLabel={(v) => new Date(v + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
            series={[{ key: 'match', name: 'Accent match' }]} yDomain={[0, 100]} empty="Appears after your first pronunciation recordings." />
        )}
        <ChartCard title="Words learned" subtitle="Cumulative" data={t.vocab_cumulative} x="day" xLabel={(v) => `Day ${v}`} series={[{ key: 'words', name: 'Words' }]} />
        <ChartCard title="Daily completion" data={t.daily} x="day" kind="bar" xLabel={(v) => `Day ${v}`} series={[{ key: 'percentage', name: 'Completed' }]} unit="%" yDomain={[0, 100]} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="font-medium">Most frequent fillers</div>
          {t.filler_breakdown.length ? (
            <table className="mt-3 w-full text-sm">
              <tbody>
                {t.filler_breakdown.map(([w, n]: [string, number]) => (
                  <tr key={w} className="border-t border-zinc-100 dark:border-zinc-800"><td className="py-1.5">“{w}”</td><td className="py-1.5 text-right tabular-nums">{n}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <EmptyState title="No fillers detected yet" />}
        </Card>
        <Card>
          <div className="font-medium">Weekly comparison</div>
          {t.weekly.length ? (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-zinc-500"><th className="py-1">Week</th><th>Days done</th><th>Tasks</th><th>Speaking</th><th>Fillers/min</th><th>WPM</th><th>Spelling</th></tr></thead>
                <tbody>
                  {t.weekly.map((w: any) => (
                    <tr key={w.week} className="border-t border-zinc-100 tabular-nums dark:border-zinc-800">
                      <td className="py-1.5">{w.week} <span className="text-xs text-zinc-400">({w.days})</span></td><td>{w.days_completed}/7</td><td>{w.task_completion}%</td>
                      <td>{fmt(w.speaking_minutes, 1)}m</td><td>{fmt(w.fillers_per_minute, 1)}</td><td>{fmt(w.average_wpm)}</td><td>{fmt(w.spelling_accuracy, 0, '%')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <EmptyState title="Appears after your first completed day" />}
        </Card>
      </div>
    </div>
  )
}

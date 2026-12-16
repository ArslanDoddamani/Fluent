import { useState } from 'react'
import { Badge, Card, EmptyState, ErrorBox, Loading, PageHeader, Segmented, SpeakButton } from '../components/ui'
import { useApi } from '../lib/hooks'

type Tab = 'spelling' | 'grammar' | 'vocabulary' | 'pronunciation' | 'fillers'

export default function Notebook() {
  const nb = useApi<any>('/api/progress/notebook')
  const [tab, setTab] = useState<Tab>('spelling')
  const [showResolved, setShowResolved] = useState(false)
  if (nb.loading) return <Loading />
  if (nb.error) return <ErrorBox error={nb.error} onRetry={() => nb.reload()} />
  const n = nb.data
  const grammar = n.grammar.filter((g: any) => showResolved || !g.resolved)

  return (
    <div className="space-y-6">
      <PageHeader title="Mistake notebook" subtitle="Every mistake is tracked and scheduled for review until you get it right consistently." />
      <Segmented value={tab} onChange={setTab} options={[
        { value: 'spelling', label: `Spelling (${n.spelling.length})` },
        { value: 'grammar', label: `Grammar (${n.grammar.filter((g: any) => !g.resolved).length})` },
        { value: 'vocabulary', label: `Vocabulary (${n.vocabulary.length})` },
        { value: 'pronunciation', label: `Pronunciation (${n.pronunciation.length})` },
        { value: 'fillers', label: 'Fillers' },
      ]} />

      {tab === 'spelling' && (n.spelling.length ? (
        <div className="grid gap-3 md:grid-cols-2">
          {n.spelling.map((s: any) => (
            <Card key={s.word} className="p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2"><span className="text-lg font-semibold">{s.word}</span><SpeakButton text={s.word} /></div>
                {s.mastered ? <Badge tone="green">Mastered</Badge> : <Badge tone="amber">Review {s.due}</Badge>}
              </div>
              <div className="mt-2 text-sm">
                <span className="text-zinc-500">You wrote: </span>
                {s.attempts.map((a: string) => <span key={a} className="mr-2 font-mono text-red-600 line-through decoration-red-300">{a || '(blank)'}</span>)}
              </div>
              {s.pattern && <div className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">{s.pattern}{s.explanation ? ` — ${s.explanation}` : ''}</div>}
              {s.memory_tip && <div className="mt-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-800 dark:bg-brand-900/30 dark:text-brand-200">💡 {s.memory_tip}</div>}
              <div className="mt-2 text-xs text-zinc-500">{s.wrong} wrong · {s.correct} correct</div>
            </Card>
          ))}
        </div>
      ) : <EmptyState title="No spelling mistakes recorded yet" />)}

      {tab === 'grammar' && (
        <div className="space-y-4">
          {n.grammar_categories.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {n.grammar_categories.map(([c, k]: [string, number]) => <Badge key={c} tone="brand">{c} · {k}</Badge>)}
            </div>
          )}
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={showResolved} onChange={(e) => setShowResolved(e.target.checked)} /> Show resolved</label>
          {grammar.length ? grammar.map((g: any) => (
            <Card key={g.id} className="p-4">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Badge>{g.category}</Badge><Badge tone="zinc">from {g.source}</Badge>{g.day && <span className="text-zinc-500">Day {g.day}</span>}
                {g.resolved ? <Badge tone="green">Resolved</Badge> : g.practiced > 0 && <span className="text-zinc-500">practised {g.practiced}× · {g.correct} correct</span>}
              </div>
              <div className="mt-2 text-sm"><span className="text-red-600 line-through decoration-red-300">{g.original}</span></div>
              <div className="text-sm font-medium text-emerald-700 dark:text-emerald-400">{g.corrected}</div>
              {g.explanation && <div className="mt-1 text-sm text-zinc-500">{g.explanation}</div>}
            </Card>
          )) : <EmptyState title="No grammar mistakes to review" />}
        </div>
      )}

      {tab === 'vocabulary' && (n.vocabulary.length ? (
        <Card className="p-0">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-zinc-500"><th className="px-4 py-2">Word</th><th>Meaning</th><th>Forgotten</th><th>Recalled</th><th>Status</th></tr></thead>
            <tbody>{n.vocabulary.map((v: any) => (
              <tr key={v.word} className="border-t border-zinc-100 dark:border-zinc-800">
                <td className="px-4 py-2 font-medium">{v.word}</td><td className="text-zinc-600 dark:text-zinc-300">{v.meaning}</td>
                <td className="tabular-nums">{v.wrong}</td><td className="tabular-nums">{v.correct}</td><td><Badge>{v.status}</Badge></td>
              </tr>))}
            </tbody>
          </table>
        </Card>
      ) : <EmptyState title="No forgotten words yet" />)}

      {tab === 'pronunciation' && (n.pronunciation.length ? (
        <div className="grid gap-3 md:grid-cols-2">
          {n.pronunciation.map((p: any, i: number) => (
            <Card key={i} className="flex items-start gap-3 p-4">
              <SpeakButton text={p.word} />
              <div className="flex-1"><div className="font-medium">{p.word} <span className="text-xs text-zinc-500">×{p.count}</span></div><div className="text-sm text-zinc-500">{p.issue}</div></div>
            </Card>
          ))}
        </div>
      ) : <EmptyState title="No pronunciation issues recorded yet">Pronunciation issues come from audio analysis of your recordings.</EmptyState>)}

      {tab === 'fillers' && (n.fillers.length ? (
        <Card>
          <p className="mb-3 text-sm text-zinc-500">Across all recordings. Practise replacing these with a short silent pause.</p>
          {n.fillers.map(([w, c]: [string, number]) => {
            const max = n.fillers[0][1]
            return (
              <div key={w} className="mb-2 flex items-center gap-3 text-sm">
                <span className="w-28">“{w}”</span>
                <div className="h-2 flex-1 rounded-full bg-zinc-100 dark:bg-zinc-800"><div className="h-full rounded-full bg-[#257de0] dark:bg-[#338ced]" style={{ width: `${(100 * c) / max}%` }} /></div>
                <span className="w-10 text-right tabular-nums">{c}</span>
              </div>
            )
          })}
        </Card>
      ) : <EmptyState title="No fillers detected yet" />)}
    </div>
  )
}

import { BookOpen } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Badge, Card, EmptyState, ErrorBox, Loading, PageHeader, Segmented, SpeakButton } from '../components/ui'
import { useApi } from '../lib/hooks'

export default function WordBank() {
  const words = useApi<any>('/api/progress/vocabulary')
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<'all' | 'new' | 'learning' | 'known'>('all')
  const list = useMemo(() => (words.data?.words || []).filter((w: any) =>
    (status === 'all' || w.status === status) && (!q || w.word.toLowerCase().includes(q.toLowerCase()) || w.meaning.toLowerCase().includes(q.toLowerCase()))), [words.data, q, status])
  if (words.loading) return <Loading />
  if (words.error) return <ErrorBox error={words.error} onRetry={() => words.reload()} />
  const all = words.data.words
  const count = (s: string) => all.filter((w: any) => w.status === s).length

  return (
    <div className="space-y-5">
      <PageHeader title="Word bank" subtitle={`${all.length} words · reviewed with spaced repetition until you can recall and use them reliably`} />
      <div className="flex flex-wrap items-center gap-3">
        <input className="input max-w-xs" placeholder="Search words or meanings" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
        <Segmented value={status} onChange={setStatus} options={[
          { value: 'all', label: `All (${all.length})` }, { value: 'new', label: `New (${count('new')})` },
          { value: 'learning', label: `Learning (${count('learning')})` }, { value: 'known', label: `Mastered (${count('known')})` },
        ]} />
      </div>
      {list.length === 0 ? <EmptyState icon={<BookOpen className="h-8 w-8" />} title="No words yet">Words appear here as you learn them in your daily vocabulary task.</EmptyState> : (
        <div className="grid gap-3 md:grid-cols-2">
          {list.map((w: any) => (
            <Card key={w.id} className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-1"><span className="text-lg font-semibold">{w.word}</span><SpeakButton text={w.word} /></div>
                  <div className="text-xs text-zinc-500">{w.part_of_speech} {w.pronunciation && `· ${w.pronunciation}`}</div>
                </div>
                <Badge tone={w.status === 'known' ? 'green' : w.status === 'learning' ? 'amber' : 'blue'}>{w.status === 'known' ? 'mastered' : w.status}</Badge>
              </div>
              <div className="mt-2 text-sm">{w.meaning}</div>
              {w.example && <div className="mt-1 text-sm italic text-zinc-500">“{w.example}”</div>}
              <div className="mt-2 text-xs text-zinc-500">
                {w.first_seen_day ? `Day ${w.first_seen_day} · ` : ''}{w.correct} recalled · {w.wrong} forgotten · {w.used_correctly} used correctly{w.due && w.status !== 'known' ? ` · next review ${w.due}` : ''}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

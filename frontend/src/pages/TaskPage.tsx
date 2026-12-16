import { ArrowLeft, CheckCircle2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Badge, Button, Card, ErrorBox, Loading, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAction, useApi } from '../lib/hooks'
import AssessmentTask from './tasks/AssessmentTask'
import ConversationTask from './tasks/ConversationTask'
import GrammarTask from './tasks/GrammarTask'
import ListeningTask from './tasks/ListeningTask'
import PronunciationTask from './tasks/PronunciationTask'
import SpeakingTask from './tasks/SpeakingTask'
import SpellingTask from './tasks/SpellingTask'
import VocabularyTask from './tasks/VocabularyTask'

const COMPONENTS: Record<string, React.ComponentType<any>> = {
  vocabulary: VocabularyTask,
  spelling: SpellingTask,
  speaking: SpeakingTask,
  pronunciation: PronunciationTask,
  listening: ListeningTask,
  grammar: GrammarTask,
  conversation: ConversationTask,
  assessment: AssessmentTask,
}

function StatusBadge({ status }: { status: string }) {
  if (status === 'completed') return <Badge tone="green">Completed</Badge>
  if (status === 'in_progress' || status === 'started') return <Badge tone="amber">In progress</Badge>
  return <Badge>{status.replace('_', ' ')}</Badge>
}

function CompleteBanner({ taskId }: { taskId: number }) {
  const nav = useNavigate()
  const [today, setToday] = useState<any>(null)
  useEffect(() => {
    api.get('/api/today').then(setToday).catch(() => {})
  }, [taskId])
  const next = today?.lesson?.next_task_id
  const all = today?.lesson && next == null
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 dark:border-emerald-900 dark:bg-emerald-950/30">
      <div className="flex items-center gap-3">
        <CheckCircle2 className="h-6 w-6 text-emerald-600" />
        <div>
          <div className="font-semibold text-emerald-900 dark:text-emerald-200">Task complete</div>
          <div className="text-sm text-emerald-800/80 dark:text-emerald-300/80">{all ? "That's every task for today — well done." : 'Review your feedback below, then continue when ready.'}</div>
        </div>
      </div>
      {next != null && next !== taskId ? (
        <Button onClick={() => nav(`/task/${next}`)}>Next task</Button>
      ) : (
        <Button variant="secondary" onClick={() => nav('/')}>
          Back to Today
        </Button>
      )}
    </div>
  )
}

export default function TaskPage() {
  const { id } = useParams()
  const { data: task, error, loading, reload } = useApi<any>(id ? `/api/tasks/${id}` : null, {
    pollWhile: (t) => t.generation === 'pending',
    intervalMs: 2000,
  })
  const retry = useAction(async () => {
    await api.post(`/api/tasks/${id}/retry-generation`)
    await reload(true)
  })

  const back = (
    <Link to="/" className="mb-4 inline-flex items-center gap-1 text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">
      <ArrowLeft className="h-4 w-4" /> Back to Today
    </Link>
  )

  if (loading && !task) return <Loading label="Loading task…" />
  if (!task) return (
    <div className="mx-auto max-w-3xl">
      {back}
      <ErrorBox error={error || 'Task not found'} onRetry={() => void reload()} />
    </div>
  )

  const Comp = COMPONENTS[task.type]
  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-16">
      <div>
        {back}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="label">Day {task.day}</div>
            <h1 className="text-2xl font-semibold tracking-tight">{task.title}</h1>
            {task.subtitle && <div className="mt-1 text-sm text-zinc-500">{task.subtitle}</div>}
          </div>
          <StatusBadge status={task.status} />
        </div>
      </div>

      {task.status === 'completed' && <CompleteBanner taskId={task.id} />}
      {error && <ErrorBox error={error} onRetry={() => void reload(true)} />}

      {task.generation === 'pending' ? (
        <Card className="flex flex-col items-center gap-3 py-12 text-center">
          <Spinner label="Preparing today's exercise…" />
          <p className="max-w-sm text-sm text-zinc-500">Your coach is writing this exercise for you. It usually takes a few seconds — this page updates automatically.</p>
        </Card>
      ) : task.generation === 'error' ? (
        <Card className="space-y-3">
          <div className="font-medium">We couldn't prepare this exercise.</div>
          <ErrorBox error={task.generation_error || 'Unknown error'} />
          <ErrorBox error={retry.error} />
          <Button onClick={() => void retry.run()} loading={retry.busy}>
            Retry
          </Button>
        </Card>
      ) : Comp ? (
        <Comp key={task.id} task={task} onChanged={() => reload(true)} />
      ) : (
        <ErrorBox error={`Unknown task type: ${task.type}`} />
      )}
    </div>
  )
}

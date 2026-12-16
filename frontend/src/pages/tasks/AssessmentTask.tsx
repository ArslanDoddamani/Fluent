import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, ErrorBox, InfoBox, Loading } from '../../components/ui'
import type { TaskProps } from '../../components/tasks/shared'
import { api } from '../../lib/api'
import { useApi } from '../../lib/hooks'

export default function AssessmentTask({ task, onChanged }: TaskProps) {
  const c = task.content
  const a = useApi<any>(`/api/assessments/${c.assessment_id}`)
  const synced = useRef(false)
  const status: string | undefined = a.data?.status

  useEffect(() => {
    if (status === 'completed' && task.status !== 'completed' && !synced.current) {
      synced.current = true
      api.post(`/api/tasks/${task.id}/check`).then(() => onChanged()).catch(() => (synced.current = false))
    }
  }, [status, task.id, task.status, onChanged])

  if (a.loading) return <Loading />
  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">Checkpoint</Badge>
          <h2 className="font-semibold capitalize">{c.kind} assessment</h2>
          <Badge>{c.form} form</Badge>
          {status && <Badge tone={status === 'completed' ? 'green' : 'amber'}>{status.replace('_', ' ')}</Badge>}
        </div>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          A checkpoint measures your real progress across vocabulary, spelling, grammar, listening, speaking and pronunciation. Take it when you are rested and in a quiet place. You can pause and resume at any time.
        </p>
        <ErrorBox error={a.error} onRetry={() => void a.reload()} />
        {status === 'completed' ? (
          <div className="flex flex-wrap gap-2">
            <Link to={`/assessment/${c.assessment_id}/report`}>
              <Button>View your report</Button>
            </Link>
          </div>
        ) : (
          <Link to={`/assessment/${c.assessment_id}`}>
            <Button size="lg">{a.data && (Object.keys(a.data.responses || {}).length > 0 || a.data.sections?.some((x: any) => x.completed)) ? 'Resume assessment' : 'Start assessment'}</Button>
          </Link>
        )}
      </Card>
      {status === 'completed' && task.status !== 'completed' && <InfoBox>Syncing completion…</InfoBox>}
    </div>
  )
}

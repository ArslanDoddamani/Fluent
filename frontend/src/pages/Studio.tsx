import { Navigate, useParams } from 'react-router-dom'
import { EmptyState, ErrorBox, Loading, PageHeader } from '../components/ui'
import { useApi } from '../lib/hooks'
import { TASK_LABELS } from '../lib/skills'

/** Sidebar practice links open today's task of that type. */
export default function Studio() {
  const { type = '' } = useParams()
  const today = useApi<any>('/api/today')
  if (today.loading) return <Loading />
  if (today.error) return <ErrorBox error={today.error} onRetry={() => today.reload()} />
  const lesson = today.data?.lesson
  if (today.data?.state === 'onboarding') return <Navigate to="/welcome" replace />
  const task = lesson?.tasks.find((t: any) => t.type === type)
  if (task) return <Navigate to={`/task/${task.id}`} replace />
  if (type === 'vocabulary') return <Navigate to="/words" replace />
  return (
    <div>
      <PageHeader title={TASK_LABELS[type] || 'Practice'} />
      <EmptyState title={`No ${TASK_LABELS[type]?.toLowerCase() || ''} task today`}>
        {today.data?.state === 'ready_to_start'
          ? <>Your 90-day plan hasn't started yet. Press <b>Start Day 1</b> on the Today page when you're ready.</>
          : lesson?.assessment_kind
          ? "Today is a checkpoint assessment day, so today's training is lighter. This practice returns tomorrow."
          : 'This task is not part of today’s plan.'}
      </EmptyState>
    </div>
  )
}

import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Recorder } from '../components/Recorder'
import { SpeakingFeedback } from '../components/SpeakingFeedback'
import { BasisBadge, ConfidencePicker } from '../components/ui'

test('basis badges never present transcript analysis as audio analysis', () => {
  render(<><BasisBadge basis="transcript" /><BasisBadge basis="audio" /><BasisBadge basis={null} /></>)
  expect(screen.getByText('Transcript only')).toBeInTheDocument()
  expect(screen.getByText('Audio analysis')).toBeInTheDocument()
  expect(screen.getByText('Unavailable')).toBeInTheDocument()
})

test('confidence picker reports the chosen value', async () => {
  const onChange = vi.fn()
  render(<ConfidencePicker value={null} onChange={onChange} />)
  await userEvent.click(screen.getByRole('button', { name: /4 · Confident/ }))
  expect(onChange).toHaveBeenCalledWith(4)
})

test('recorder explains when the microphone is unavailable', () => {
  render(<Recorder onSubmit={() => {}} />)
  expect(screen.getByRole('alert')).toHaveTextContent(/Recording unavailable/)
})

test('speaking feedback highlights only the detected filler tokens', () => {
  const attempt = {
    recording_id: 1, transcript: 'Um, I like Python, like, a lot.', transcription_source: 'audio_model',
    metrics: { duration_seconds: 10, word_count: 6, filler_count: 2, fillers: { 'um/uh': 1, like: 1 },
      // token indexes from the backend tokenizer: Um(0) ,(1) I(2) like(3) Python(4) ,(5) like(6)
      filler_occurrences: [{ index: 0, token: 'um/uh', kind: 'hesitation' }, { index: 6, token: 'like', kind: 'discourse' }] },
    evaluation: null, evaluation_error: null, previous: {},
  }
  const { container } = render(<SpeakingFeedback attempt={attempt as any} />)
  const marks = [...container.querySelectorAll('mark')].map((m) => m.textContent)
  expect(marks).toEqual(['Um', 'like'])  // "I like Python" is a verb, not a filler
})

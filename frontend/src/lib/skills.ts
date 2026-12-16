export const SKILLS = [
  'speaking_fluency', 'vocabulary', 'spelling', 'pronunciation', 'accent_intelligibility', 'grammar',
  'listening', 'sentence_formation', 'professional_communication', 'confidence',
] as const
export type Skill = (typeof SKILLS)[number]

export const SKILL_LABELS: Record<string, string> = {
  speaking_fluency: 'Speaking fluency', vocabulary: 'Vocabulary', spelling: 'Spelling', pronunciation: 'Pronunciation',
  accent_intelligibility: 'Accent intelligibility', grammar: 'Grammar', listening: 'Listening',
  sentence_formation: 'Sentence formation', professional_communication: 'Professional communication', confidence: 'Confidence',
}
export const SKILL_SHORT: Record<string, string> = {
  speaking_fluency: 'Fluency', vocabulary: 'Vocabulary', spelling: 'Spelling', pronunciation: 'Pronunciation',
  accent_intelligibility: 'Intelligibility', grammar: 'Grammar', listening: 'Listening',
  sentence_formation: 'Sentences', professional_communication: 'Professional', confidence: 'Confidence',
}
export const TASK_LABELS: Record<string, string> = {
  vocabulary: 'Vocabulary', spelling: 'Spelling', speaking: 'Speaking', pronunciation: 'Pronunciation',
  listening: 'Listening', grammar: 'Grammar', conversation: 'Conversation', assessment: 'Assessment',
}
export const fmt = (v: number | null | undefined, digits = 0, suffix = '') =>
  v == null ? '—' : `${Number(v).toFixed(digits)}${suffix}`

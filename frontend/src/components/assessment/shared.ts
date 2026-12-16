export const SKILLS = ['speaking_fluency', 'vocabulary', 'spelling', 'pronunciation', 'accent_intelligibility', 'grammar', 'listening', 'sentence_formation', 'professional_communication', 'confidence'] as const
export const SKILL_LABELS: Record<string, string> = {
  speaking_fluency: 'Speaking fluency', vocabulary: 'Vocabulary', spelling: 'Spelling', pronunciation: 'Pronunciation',
  accent_intelligibility: 'Accent intelligibility', grammar: 'Grammar', listening: 'Listening', sentence_formation: 'Sentence formation',
  professional_communication: 'Professional communication', confidence: 'Confidence',
}
export const label = (k: string) => SKILL_LABELS[k] || k
export const fmt = (n: number | null | undefined) => (n == null ? '—' : String(Math.round(n)))

export function evidenceText(ev: Record<string, any> | undefined): string {
  if (!ev) return ''
  const parts: string[] = []
  for (const [k, v] of Object.entries(ev)) {
    if (v == null || typeof v === 'object') continue
    if (k === 'note') continue
    if (k === 'target_accent_match') { parts.push(`accent goal match: ${v}/100 (not part of this score)`); continue }
    parts.push(`${k.replace(/_/g, ' ')}: ${v}`)
  }
  const obj = ev.objective
  if (obj && typeof obj === 'object' && obj.wpm) parts.unshift(`${obj.wpm} words/min over ${obj.speaking_minutes} min`)
  return parts.join(' · ')
}

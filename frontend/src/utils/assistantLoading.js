export const DECISION_QUERY_PATTERNS = [
  /\bbunk\b/i,
  /\bskip\b/i,
  /\bmiss\b.*\b(class|classes|college|lab|labs|lecture|lectures|today|tomorrow|session)\b/i,
  /\b(attend|go to)\b.*\b(class|classes|college|lab|labs|today|all)\b/i,
  /\bshould i (attend|go|skip|bunk|miss)\b/i,
  /\bcan i (bunk|skip|miss)\b/i,
  /\bis today important\b/i,
  /\b(which|what)\s+(classes|class|sessions|lectures|labs)\s+(are|is)\s+(?:most\s+|very\s+|really\s+)?important\b/i,
  /\b(which|what)\s+(are|is)\s+(?:the\s+)?(?:most\s+|very\s+|really\s+)?important\s+(classes|class|sessions|lectures|labs)\b/i,
  /\b(are|is)\s+(?:today'?s\s+)?(classes|college|today)\s+(?:most\s+|very\s+)?important\b/i,
  /\bwhat classes do i have today\b/i,
  /\btoday'?s (schedule|classes|timetable|attendance|plan)\b/i,
  /\bmy attendance\b/i,
  /\battendance (risk|status|percentage|safe|below)\b/i,
  /\b75%\b/i,
]

const STUDY_QUERY_PATTERN =
  /\b(what|explain|define|derive|describe|how|why|state|law|theorem|formula|difference|compare|drift|fermi|hall|semiconductor|conductor|eigenvalue|matrix|physics)\b/i

export function getAssistantLoadingMessage(questionText, subjectId) {
  const text = String(questionText || '').trim()
  if (DECISION_QUERY_PATTERNS.some((pattern) => pattern.test(text))) {
    return 'Analyzing your academic situation...'
  }
  if (subjectId || STUDY_QUERY_PATTERN.test(text)) {
    return 'Searching your study materials...'
  }
  return 'CampusPilot is thinking...'
}

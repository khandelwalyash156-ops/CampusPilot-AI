import { useState, useRef, useEffect } from 'react'

const STARTER_PROMPTS = [
  'Can I bunk college today?',
  'Which classes are important today?',
  'What is Fermi energy?',
  'Explain drift velocity of electrons.',
]

const VERDICT_BADGES = {
  attend_all: { label: 'Attend All', cls: 'strong' },
  attend_priority_sessions: { label: 'Prioritise Key Classes', cls: 'recommend' },
  flexible: { label: 'Flexible Today', cls: 'safe' },
  day_completed: { label: 'Day Completed', cls: 'neutral' },
  no_classes: { label: 'No Classes', cls: 'neutral' },
}

const LEVEL_BADGES = {
  strongly_recommend_attending: { label: 'Strongly Recommend', cls: 'strong' },
  recommend_attending: { label: 'Recommend', cls: 'recommend' },
  consider_academic_importance: { label: 'Academic Importance', cls: 'safe' },
  lower_urgency: { label: 'Lower Urgency', cls: 'neutral' },
  completed: { label: 'Completed', cls: 'neutral' },
}

function DailyDecisionCard({ decision }) {
  const verdict = VERDICT_BADGES[decision.day_verdict] || {
    label: decision.day_verdict,
    cls: 'neutral',
  }

  return (
    <div className="decision-card">
      <div className="decision-card-header">
        <div>
          <span className="decision-kicker">DAILY ACADEMIC DECISION</span>
          <div className="decision-date">
            {decision.weekday} · {decision.date} · {decision.current_time_ist} IST
          </div>
        </div>
        <span className={`decision-badge ${verdict.cls}`}>{verdict.label}</span>
      </div>

      {decision.today_events && decision.today_events.length > 0 && (
        <div className="decision-events-banner">
          <strong>Today&apos;s Events:</strong>{' '}
          {decision.today_events
            .map((ev) => `${ev.title} (${ev.event_type})`)
            .join(', ')}
        </div>
      )}

      {decision.sessions && decision.sessions.length > 0 && (
        <div className="decision-sessions-list">
          {decision.sessions.map((s) => {
            const lvl = LEVEL_BADGES[s.recommendation_level] || {
              label: s.recommendation_label,
              cls: 'neutral',
            }
            return (
              <div
                className={`decision-session-item ${s.time_status === 'completed' ? 'is-completed' : ''}`}
                key={`${s.timetable_entry_id}-${s.hour_index}`}
              >
                <div className="decision-session-top">
                  <div>
                    <strong>{s.title}</strong>
                    <small>
                      {s.start_time}–{s.end_time}
                      {s.is_lab_split ? ` · Hour ${s.hour_index}` : ''}
                      {` · ${s.time_status}`}
                    </small>
                  </div>
                  <span className={`decision-badge ${lvl.cls}`}>{lvl.label}</span>
                </div>

                {s.attendance_data_available ? (
                  <div className="decision-metrics">
                    <span>Now: {s.current_percentage}%</span>
                    <span>Attend: {s.projected_if_attend}%</span>
                    <span>Miss: {s.projected_if_absent}%</span>
                  </div>
                ) : (
                  <div className="decision-metrics muted">
                    <span>Attendance not recorded</span>
                  </div>
                )}

                {s.reasons && s.reasons.length > 0 && (
                  <p className="decision-reason">{s.reasons.join(' ')}</p>
                )}
              </div>
            )
          })}
        </div>
      )}

      {decision.lab_combined_impacts && decision.lab_combined_impacts.length > 0 && (
        <div className="decision-lab-summary">
          {decision.lab_combined_impacts.map((lab) => (
            <div key={lab.timetable_entry_id}>
              <strong>2-Hr Lab Impact ({lab.title}):</strong> Missing all{' '}
              {lab.remaining_hours} remaining hrs → {lab.projected_if_miss_all}% (vs{' '}
              {lab.projected_if_attend_all}% if attended).
            </div>
          ))}
        </div>
      )}

      {decision.missing_data_notes && decision.missing_data_notes.length > 0 && (
        <div className="decision-missing-notes">
          {decision.missing_data_notes.join(' ')}
        </div>
      )}
    </div>
  )
}

export default function AssistantScreen({
  subjects,
  messages,
  selectedSubjectId,
  onSubjectChange,
  onSendMessage,
  onClearChat,
  sending,
  loadingText = 'CampusPilot is thinking...',
  error,
}) {
  const [input, setInput] = useState('')
  const threadEndRef = useRef(null)

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  function handleSubmit(e) {
    e.preventDefault()
    const trimmed = input.trim()
    if (!trimmed || sending) return
    setInput('')
    onSendMessage(trimmed)
  }

  return (
    <>
      <section className="page-heading">
        <h1>AI Study Assistant</h1>
        <p>
          Ask exam-focused questions grounded in your uploaded study materials.
        </p>
      </section>

      <section className="panel assistant-workspace">
        <div className="assistant-toolbar">
          <div className="assistant-filter">
            <label htmlFor="assistant-subject-select">Subject Scope</label>
            <select
              id="assistant-subject-select"
              value={selectedSubjectId}
              onChange={(e) => onSubjectChange(e.target.value)}
              disabled={sending}
            >
              <option value="">All Subjects</option>
              {subjects.map((subj) => (
                <option key={subj.id} value={subj.id}>
                  {subj.name} {subj.subject_code ? `(${subj.subject_code})` : ''}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="clear-chat-btn"
            onClick={onClearChat}
            disabled={sending || messages.length === 0}
          >
            Clear Chat
          </button>
        </div>

        <div className="chat-thread" aria-live="polite">
          {messages.length === 0 ? (
            <div className="chat-empty">
              <div className="gold-label">✦ GROUNDED RAG ASSISTANT ✦</div>
              <p>
                Ask a question from your indexed PDFs. Answers cite the exact
                source document and page number.
              </p>
              <div className="starter-prompts">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    className="starter-chip"
                    disabled={sending}
                    onClick={() => onSendMessage(prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`chat-bubble-row ${msg.role === 'user' ? 'user' : 'assistant'}`}
              >
                <div className={`chat-bubble ${msg.role}`}>
                  <div className="chat-role-label">
                    {msg.role === 'user' ? 'You' : 'CampusPilot AI'}
                  </div>
                  <div className="chat-text">{msg.content}</div>

                  {msg.role === 'assistant' && msg.decision && (
                    <DailyDecisionCard decision={msg.decision} />
                  )}

                  {msg.role === 'assistant' &&
                    msg.grounded !== false &&
                    Array.isArray(msg.sources) &&
                    msg.sources.length > 0 && (
                    <div className="chat-sources">
                      <span className="sources-heading">Sources</span>
                      <div className="source-pills">
                        {msg.sources.map((src, idx) => (
                          <span
                            className="source-pill"
                            key={`${src.document_name}-${src.page_number}-${idx}`}
                          >
                            {src.document_name}
                            {src.subject_name ? ` · ${src.subject_name}` : ''}
                            {` · p. ${src.page_number}`}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.role === 'assistant' && msg.grounded === false && (
                    <span className="ungrounded-note">
                      No supporting passage found in the selected study materials.
                    </span>
                  )}
                </div>
              </div>
            ))
          )}

          {sending && (
            <div className="chat-bubble-row assistant">
              <div className="chat-bubble assistant loading-bubble">
                <div className="chat-role-label">CampusPilot AI</div>
                <div className="chat-text">{loadingText}</div>
              </div>
            </div>
          )}

          <div ref={threadEndRef} />
        </div>

        {error && <p className="api-error">{error}</p>}

        <form className="chat-composer" onSubmit={handleSubmit}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question about your study materials..."
            disabled={sending}
            aria-label="Ask a study question"
          />
          <button
            type="submit"
            className="send-chat-btn"
            disabled={sending || !input.trim()}
          >
            {sending ? 'Sending...' : 'Ask'}
          </button>
        </form>
      </section>
    </>
  )
}

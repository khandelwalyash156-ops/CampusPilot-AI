import { useState, useEffect, useCallback } from 'react'
import {
  getAttendanceSummary,
  getDailyAttendance,
  markHourlyAttendance,
} from '../api'

function getLocalTodayIso() {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function shiftIsoDate(isoDate, deltaDays) {
  const [y, m, d] = isoDate.split('-').map(Number)
  const dt = new Date(y, m - 1, d + deltaDays)
  const year = dt.getFullYear()
  const month = String(dt.getMonth() + 1).padStart(2, '0')
  const day = String(dt.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export default function AttendanceScreen({ studentId = 4, onAttendanceUpdated }) {
  const todayIso = getLocalTodayIso()
  const [selectedDate, setSelectedDate] = useState(todayIso)
  const [summary, setSummary] = useState([])
  const [daily, setDaily] = useState(null)
  const [loading, setLoading] = useState(true)
  const [savingKey, setSavingKey] = useState('')
  const [error, setError] = useState('')

  const loadAttendanceData = useCallback(
    async (dateStr) => {
      const [summaryData, dailyData] = await Promise.all([
        getAttendanceSummary(studentId),
        getDailyAttendance(studentId, dateStr),
      ])
      setSummary(summaryData)
      setDaily(dailyData)
      setError('')
    },
    [studentId]
  )

  useEffect(() => {
    let active = true
    Promise.all([
      getAttendanceSummary(studentId),
      getDailyAttendance(studentId, selectedDate),
    ])
      .then(([summaryData, dailyData]) => {
        if (!active) return
        setSummary(summaryData)
        setDaily(dailyData)
        setError('')
      })
      .catch((err) => {
        if (!active) return
        setError(err.message || 'Unable to load attendance data')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [studentId, selectedDate])

  async function handleMark(session, nextStatus) {
    const key = `${session.timetable_entry_id}-${session.hour_index}`
    if (savingKey === key || session.attendance_status === nextStatus) {
      return
    }

    try {
      setSavingKey(key)
      setError('')
      await markHourlyAttendance(studentId, {
        timetable_entry_id: session.timetable_entry_id,
        class_date: selectedDate,
        hour_index: session.hour_index,
        status: nextStatus,
      })
      await loadAttendanceData(selectedDate)
      if (onAttendanceUpdated) {
        onAttendanceUpdated()
      }
    } catch (err) {
      setError(err.message || 'Failed to update attendance')
    } finally {
      setSavingKey('')
    }
  }

  const sessions = daily?.sessions || []
  const isBaselineLocked = sessions.some((s) => s.is_locked_by_baseline)
  const isFutureDate = Boolean(daily?.is_future_date) || selectedDate > todayIso
  const safeSubjects = summary.filter((s) => s.status === 'safe').length
  const belowSubjects = summary.filter((s) => s.status === 'below_required').length

  return (
    <>
      <section className="page-heading">
        <h1>Attendance Tracker</h1>
        <p>
          Track hourly classes &amp; two-hour labs on top of your Dec 4, 2026 baseline.
        </p>
      </section>

      <section className="attendance-overview-pills">
        <div className="pill-stat">
          <span className="pill-label">SAFE (≥75%)</span>
          <strong className="pill-value green">{loading ? '--' : safeSubjects}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">BELOW 75%</span>
          <strong className="pill-value red">{loading ? '--' : belowSubjects}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">DAY HOURS</span>
          <strong className="pill-value">{loading ? '--' : daily?.total_sessions ?? 0}</strong>
        </div>
      </section>

      {error && <p className="api-error">{error}</p>}

      <section className="panel attendance-daily-panel">
        <div className="panel-heading">
          <div>
            <h3>Daily Hourly Log</h3>
            <span className="panel-tag">
              {daily ? `${daily.day.toUpperCase()} · ${daily.date}` : selectedDate}
            </span>
          </div>

          <div className="date-controls">
            <button
              type="button"
              className="date-step-btn"
              onClick={() => setSelectedDate((prev) => shiftIsoDate(prev, -1))}
              aria-label="Previous day"
            >
              ‹
            </button>
            <input
              type="date"
              className="date-input"
              value={selectedDate}
              max={todayIso}
              onChange={(e) => {
                if (e.target.value) {
                  setSelectedDate(e.target.value)
                }
              }}
              aria-label="Select class date"
            />
            <button
              type="button"
              className="date-step-btn"
              onClick={() => {
                const next = shiftIsoDate(selectedDate, 1)
                if (next <= todayIso) {
                  setSelectedDate(next)
                }
              }}
              disabled={selectedDate >= todayIso}
              aria-label="Next day"
            >
              ›
            </button>
          </div>
        </div>

        {isBaselineLocked && (
          <div className="attendance-notice">
            Classes on or before <strong>2026-12-04</strong> are included in your
            imported university baseline. Select a date after Dec 4, 2026 to mark
            new hours.
          </div>
        )}

        {isFutureDate && (
          <div className="attendance-notice">
            Future dates cannot be marked in advance.
          </div>
        )}

        {loading && !daily ? (
          <div className="empty-state">Loading daily schedule...</div>
        ) : sessions.length === 0 ? (
          <div className="empty-state">
            No academic classes scheduled for {daily?.day || 'this day'}.
          </div>
        ) : (
          <div className="hourly-list">
            {sessions.map((session) => {
              const key = `${session.timetable_entry_id}-${session.hour_index}`
              const isSaving = savingKey === key
              const disabled = isSaving || session.is_locked_by_baseline || isFutureDate
              const status = session.attendance_status

              return (
                <div className="hourly-item" key={key}>
                  <div className="hourly-meta">
                    <div className="hourly-title-row">
                      <strong>{session.subject_name || session.title}</strong>
                      {session.is_lab_split && (
                        <span className="lab-hour-badge">
                          Lab · Hour {session.hour_index}
                        </span>
                      )}
                    </div>
                    <small>
                      {session.title} · {session.start_time}–{session.end_time}
                      {session.location ? ` · Room ${session.location}` : ''}
                    </small>
                  </div>

                  <div className="tri-toggle" role="group" aria-label={`Attendance for ${session.title} hour ${session.hour_index}`}>
                    <button
                      type="button"
                      className={`tri-btn present ${status === 'present' ? 'active' : ''}`}
                      disabled={disabled}
                      onClick={() => handleMark(session, 'present')}
                    >
                      Present
                    </button>
                    <button
                      type="button"
                      className={`tri-btn absent ${status === 'absent' ? 'active' : ''}`}
                      disabled={disabled}
                      onClick={() => handleMark(session, 'absent')}
                    >
                      Absent
                    </button>
                    <button
                      type="button"
                      className={`tri-btn not-marked ${status === 'not_marked' ? 'active' : ''}`}
                      disabled={disabled}
                      onClick={() => handleMark(session, 'not_marked')}
                    >
                      Not Marked
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      <section className="panel attendance-summary-panel">
        <div className="panel-heading">
          <h3>Subject Breakdown</h3>
          <span className="panel-tag">BASELINE + TRACKED HOURS</span>
        </div>

        {loading && summary.length === 0 ? (
          <div className="empty-state">Loading subjects...</div>
        ) : summary.length === 0 ? (
          <div className="empty-state">No subjects found.</div>
        ) : (
          <div className="subject-attendance-grid">
            {summary.map((item) => {
              const pct = Math.min(100, Math.max(0, item.attendance_percentage))
              const isSafe = item.status === 'safe'
              const isBelow = item.status === 'below_required'

              return (
                <div className="subject-att-card" key={item.subject_id}>
                  <div className="subject-att-top">
                    <div>
                      <h4>{item.subject_name}</h4>
                      <span className="subject-code-tag">
                        {item.subject_code || 'SUBJ'} · Min {item.required_percentage}%
                      </span>
                    </div>
                    <span
                      className={`status-badge ${
                        isSafe ? 'safe' : isBelow ? 'below' : 'neutral'
                      }`}
                    >
                      {isSafe ? 'Safe' : isBelow ? 'Below 75%' : 'No Data'}
                    </span>
                  </div>

                  <div className="subject-att-metrics">
                    <span className="att-percent">{item.attendance_percentage}%</span>
                    <span className="att-counts">
                      {item.attended_hours} / {item.total_hours} hrs · {item.absent_hours} absent
                    </span>
                  </div>

                  <div className="att-progress-track">
                    <div
                      className={`att-progress-fill ${isBelow ? 'below' : 'safe'}`}
                      style={{ width: `${pct}%` }}
                    />
                    <div
                      className="att-threshold-line"
                      style={{ left: `${item.required_percentage}%` }}
                      title={`Required: ${item.required_percentage}%`}
                    />
                  </div>

                  {item.baseline_date && (
                    <small className="baseline-caption">
                      Baseline ({item.baseline_date}): {item.baseline_attended_hours}/
                      {item.baseline_total_hours} hrs · New: +{item.tracked_total_hours} hrs
                    </small>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}

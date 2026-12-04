import { useState, useEffect } from 'react'
import {
  WEEKDAYS,
  filterAndSortTimetableForDay,
  formatSessionDuration,
  getDefaultSelectedWeekday,
  getKolkataDateTimeInfo,
  getSessionTimeStatus,
} from '../utils/timetable'

const TIME_STATUS_LABELS = {
  completed: 'Completed',
  ongoing: 'Ongoing',
  upcoming: 'Upcoming',
  scheduled: 'Scheduled',
}

export default function WeeklyTimetableSection({
  timetable,
  subjects,
  loading,
  error,
}) {
  const [selectedDay, setSelectedDay] = useState(() => getDefaultSelectedWeekday())
  const [kolkataInfo, setKolkataInfo] = useState(() => getKolkataDateTimeInfo())

  useEffect(() => {
    const timer = setInterval(() => {
      setKolkataInfo(getKolkataDateTimeInfo())
    }, 60_000)
    return () => clearInterval(timer)
  }, [])

  const subjectsById = {}
  for (const subj of subjects || []) {
    subjectsById[subj.id] = subj
  }

  const dayEntries = filterAndSortTimetableForDay(timetable, selectedDay)

  return (
    <section className="panel weekly-timetable-panel">
      <div className="panel-heading">
        <div>
          <h3>My Weekly Timetable</h3>
          <span className="panel-tag">
            ASIA/KOLKATA · {kolkataInfo.weekday.toUpperCase()} {kolkataInfo.hhmm}
          </span>
        </div>
        <span className="panel-tag">
          {loading ? 'LOADING' : `${dayEntries.length} SESSIONS`}
        </span>
      </div>

      <div className="weekday-tabs" role="tablist" aria-label="Select weekday">
        {WEEKDAYS.map((day) => {
          const isToday = day === kolkataInfo.weekday
          return (
            <button
              key={day}
              type="button"
              role="tab"
              aria-selected={selectedDay === day}
              className={`weekday-tab ${selectedDay === day ? 'active' : ''} ${isToday ? 'is-today' : ''}`}
              onClick={() => setSelectedDay(day)}
            >
              <span>{day.slice(0, 3)}</span>
              {isToday && <span className="today-dot" aria-label="Today" />}
            </button>
          )
        })}
      </div>

      {loading ? (
        <div className="empty-state">Loading weekly timetable...</div>
      ) : error ? (
        <div className="empty-state">
          Could not load weekly timetable: {error}
        </div>
      ) : dayEntries.length === 0 ? (
        <div className="empty-state">
          No sessions scheduled for {selectedDay}.
        </div>
      ) : (
        <div className="weekly-timetable-list">
          {dayEntries.map((entry) => {
            const subject = entry.subject_id ? subjectsById[entry.subject_id] : null
            const duration = formatSessionDuration(entry.start_time, entry.end_time)
            const timeStatus = getSessionTimeStatus(entry, selectedDay, kolkataInfo)

            return (
              <article
                className={`tt-card ${timeStatus === 'completed' ? 'is-completed' : ''}`}
                key={entry.id}
              >
                <div className="tt-card-top">
                  <div>
                    <h4>{entry.title}</h4>
                    <div className="tt-time-line">
                      <span>
                        {entry.start_time} – {entry.end_time}
                      </span>
                      {duration && <span className="tt-duration">({duration})</span>}
                      <span>· Room {entry.location || 'TBA'}</span>
                    </div>
                  </div>

                  <div className="tt-badges">
                    <span className="tt-type-badge">{entry.entry_type}</span>
                    <span className={`tt-status-badge ${timeStatus}`}>
                      {TIME_STATUS_LABELS[timeStatus] || timeStatus}
                    </span>
                  </div>
                </div>

                {(subject || entry.notes) && (
                  <div className="tt-card-meta">
                    {subject && (
                      <>
                        <span>
                          Subject: <strong>{subject.name}</strong>
                        </span>
                        <span>
                          Priority: <strong>{subject.priority ?? '--'}/10</strong>
                        </span>
                      </>
                    )}
                    {!subject && entry.notes && <span>{entry.notes}</span>}
                  </div>
                )}
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}

import { useState, useEffect } from 'react'
import { getAttendanceSummary, getStudentSubjects } from '../api'

export default function SubjectsScreen({ studentId }) {
  const [subjects, setSubjects] = useState([])
  const [attendanceBySubject, setAttendanceBySubject] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!studentId) return
    let active = true

    Promise.all([
      getStudentSubjects(studentId),
      getAttendanceSummary(studentId),
    ])
      .then(([subjectList, summaryList]) => {
        if (!active) return
        const byId = {}
        for (const item of summaryList) {
          byId[item.subject_id] = item
        }
        setSubjects(subjectList)
        setAttendanceBySubject(byId)
        setError('')
      })
      .catch((err) => {
        if (!active) return
        setError(err.message || 'Unable to load enrolled subjects')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [studentId])

  return (
    <>
      <section className="page-heading">
        <h1>Subjects</h1>
        <p>Your enrolled courses, priorities, and live attendance standing.</p>
      </section>

      {error && <p className="api-error">{error}</p>}

      <section className="panel">
        <div className="panel-heading">
          <h3>Enrolled Subjects</h3>
          <span className="panel-tag">
            {loading ? 'LOADING' : `${subjects.length} SUBJECTS`}
          </span>
        </div>

        {loading ? (
          <div className="empty-state">Loading enrolled subjects...</div>
        ) : subjects.length === 0 ? (
          <div className="empty-state">No subjects are enrolled yet.</div>
        ) : (
          <div className="subjects-grid">
            {subjects.map((subject) => {
              const att = attendanceBySubject[subject.id]
              const status = att?.status || 'not_recorded'
              const isSafe = status === 'safe'
              const isBelow = status === 'below_required'

              return (
                <article className="subject-card" key={subject.id}>
                  <div className="subject-card-top">
                    <div>
                      <h4>{subject.name}</h4>
                      <span className="subject-code-tag">
                        {subject.subject_code || 'NO CODE'}
                      </span>
                    </div>
                    <span
                      className={`status-badge ${
                        isSafe ? 'safe' : isBelow ? 'below' : 'neutral'
                      }`}
                    >
                      {isSafe
                        ? 'Safe'
                        : isBelow
                          ? `Below ${att?.required_percentage ?? 75}%`
                          : 'Not Recorded'}
                    </span>
                  </div>

                  <div className="subject-meta-row">
                    <span>
                      Credits: <strong>{subject.credits ?? '--'}</strong>
                    </span>
                    <span>
                      Priority: <strong>{subject.priority ?? '--'}/10</strong>
                    </span>
                  </div>

                  <div className="subject-att-footer">
                    {att && att.total_hours > 0 ? (
                      <>
                        <span className="subject-att-pct">
                          {att.attendance_percentage}%
                        </span>
                        <small>
                          {att.attended_hours} / {att.total_hours} hrs attended
                        </small>
                      </>
                    ) : (
                      <small>No attendance hours recorded yet</small>
                    )}
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}

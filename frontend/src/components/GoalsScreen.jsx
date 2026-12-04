import { useState, useEffect } from 'react'
import { getStudentGoals, updateGoalCompletion } from '../api'

export default function GoalsScreen({ studentId, onGoalsUpdated }) {
  const [goals, setGoals] = useState([])
  const [loading, setLoading] = useState(true)
  const [updatingId, setUpdatingId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!studentId) return
    let active = true

    getStudentGoals(studentId)
      .then((goalList) => {
        if (!active) return
        setGoals(goalList)
        setError('')
      })
      .catch((err) => {
        if (!active) return
        setError(err.message || 'Unable to load academic goals')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [studentId])

  async function handleToggleGoal(goal) {
    if (updatingId !== null) return
    const nextCompleted = !goal.completed
    try {
      setUpdatingId(goal.id)
      setError('')
      const updated = await updateGoalCompletion(studentId, goal.id, nextCompleted)
      setGoals((prev) => prev.map((g) => (g.id === goal.id ? updated : g)))
      if (onGoalsUpdated) {
        onGoalsUpdated()
      }
    } catch (err) {
      setError(err.message || 'Failed to update goal status')
    } finally {
      setUpdatingId(null)
    }
  }

  const completedCount = goals.filter((g) => Boolean(g.completed)).length
  const pendingCount = goals.length - completedCount

  return (
    <>
      <section className="page-heading">
        <h1>Academic Goals</h1>
        <p>Track your saved academic goals, priorities, and completion status.</p>
      </section>

      <section className="attendance-overview-pills">
        <div className="pill-stat">
          <span className="pill-label">TOTAL GOALS</span>
          <strong className="pill-value">{loading ? '--' : goals.length}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">PENDING</span>
          <strong className="pill-value red">{loading ? '--' : pendingCount}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">COMPLETED</span>
          <strong className="pill-value green">{loading ? '--' : completedCount}</strong>
        </div>
      </section>

      {error && <p className="api-error">{error}</p>}

      <section className="panel">
        <div className="panel-heading">
          <h3>Your Goals</h3>
          <span className="panel-tag">
            {loading ? 'LOADING' : `${pendingCount} ACTIVE`}
          </span>
        </div>

        {loading ? (
          <div className="empty-state">Loading academic goals...</div>
        ) : goals.length === 0 ? (
          <div className="empty-state">No academic goals saved yet.</div>
        ) : (
          <div className="goals-list">
            {goals.map((goal) => {
              const isCompleted = Boolean(goal.completed)
              const isUpdating = updatingId === goal.id

              return (
                <article
                  className={`goal-card ${isCompleted ? 'is-completed' : ''}`}
                  key={goal.id}
                >
                  <div className="goal-card-main">
                    <div className="goal-title-row">
                      <h4>{goal.title}</h4>
                      <span
                        className={`status-badge ${isCompleted ? 'safe' : 'neutral'}`}
                      >
                        {isCompleted ? 'Completed' : 'Pending'}
                      </span>
                    </div>

                    {goal.description && goal.description !== goal.title && (
                      <p className="goal-desc">{goal.description}</p>
                    )}

                    <div className="goal-meta-row">
                      <span>
                        Priority: <strong>{goal.priority ?? 3}/5</strong>
                      </span>
                      <span>
                        Target:{' '}
                        <strong>{goal.target_date || 'No target date'}</strong>
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    className={`goal-toggle-btn ${isCompleted ? 'completed' : ''}`}
                    disabled={isUpdating}
                    onClick={() => handleToggleGoal(goal)}
                  >
                    {isUpdating
                      ? 'Saving...'
                      : isCompleted
                        ? 'Completed ✓'
                        : 'Mark Complete'}
                  </button>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}

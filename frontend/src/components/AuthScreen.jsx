import { useState } from 'react'
import { loginStudent, registerStudent } from '../api'

export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [university, setUniversity] = useState('')
  const [course, setCourse] = useState('')
  const [semester, setSemester] = useState('1')
  const [academicYear, setAcademicYear] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')

    const trimmedEmail = email.trim()
    if (!trimmedEmail || !password) {
      setError('Please enter your email and password.')
      return
    }

    if (mode === 'register') {
      if (password.length < 8) {
        setError('Password must be at least 8 characters long.')
        return
      }
      if (!name.trim() || !university.trim() || !course.trim()) {
        setError('Please fill in your name, university, and course.')
        return
      }
    }

    try {
      setSubmitting(true)
      const student =
        mode === 'login'
          ? await loginStudent({ email: trimmedEmail, password })
          : await registerStudent({
              name: name.trim(),
              email: trimmedEmail,
              password,
              university: university.trim(),
              course: course.trim(),
              semester: Number(semester) || 1,
              academic_year: academicYear.trim() || null,
            })
      onAuthenticated(student)
    } catch (err) {
      setError(err.message || 'Authentication failed')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-logo">CP</div>
          <div>
            <h1>CampusPilot AI</h1>
            <small>PERSONAL ACADEMIC OS</small>
          </div>
        </div>

        <div className="auth-tabs" role="tablist">
          <button
            type="button"
            className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
            onClick={() => {
              setMode('login')
              setError('')
            }}
            disabled={submitting}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`auth-tab ${mode === 'register' ? 'active' : ''}`}
            onClick={() => {
              setMode('register')
              setError('')
            }}
            disabled={submitting}
          >
            Create Account
          </button>
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
          {mode === 'register' && (
            <>
              <div className="form-field">
                <label htmlFor="auth-name">Full Name</label>
                <input
                  id="auth-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your full name"
                  disabled={submitting}
                  required
                />
              </div>

              <div className="form-field">
                <label htmlFor="auth-university">University</label>
                <input
                  id="auth-university"
                  type="text"
                  value={university}
                  onChange={(e) => setUniversity(e.target.value)}
                  placeholder="e.g. Jain University"
                  disabled={submitting}
                  required
                />
              </div>

              <div className="auth-row">
                <div className="form-field">
                  <label htmlFor="auth-course">Course</label>
                  <input
                    id="auth-course"
                    type="text"
                    value={course}
                    onChange={(e) => setCourse(e.target.value)}
                    placeholder="e.g. CSE SE"
                    disabled={submitting}
                    required
                  />
                </div>

                <div className="form-field">
                  <label htmlFor="auth-semester">Semester</label>
                  <input
                    id="auth-semester"
                    type="number"
                    min="1"
                    max="12"
                    value={semester}
                    onChange={(e) => setSemester(e.target.value)}
                    disabled={submitting}
                    required
                  />
                </div>
              </div>

              <div className="form-field">
                <label htmlFor="auth-year">Academic Year (Optional)</label>
                <input
                  id="auth-year"
                  type="text"
                  value={academicYear}
                  onChange={(e) => setAcademicYear(e.target.value)}
                  placeholder="e.g. 2026-27"
                  disabled={submitting}
                />
              </div>
            </>
          )}

          <div className="form-field">
            <label htmlFor="auth-email">Email</label>
            <input
              id="auth-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@university.edu"
              autoComplete="email"
              disabled={submitting}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={
                mode === 'register' ? 'Minimum 8 characters' : 'Enter your password'
              }
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              disabled={submitting}
              required
            />
          </div>

          {error && <p className="api-error">{error}</p>}

          <button type="submit" className="auth-submit-btn" disabled={submitting}>
            {submitting
              ? mode === 'login'
                ? 'Signing in...'
                : 'Creating account...'
              : mode === 'login'
                ? 'Sign In'
                : 'Create Account'}
          </button>
        </form>
      </div>
    </div>
  )
}


import { useState, useRef, useEffect, useCallback } from 'react'
import {
  askAssistant,
  getCurrentStudent,
  getStudentDashboard,
  getStudentSubjects,
  getStudentTimetable,
  logoutStudent,
} from './api'
import AttendanceScreen from './components/AttendanceScreen'
import StudyMaterialsScreen from './components/StudyMaterialsScreen'
import AssistantScreen from './components/AssistantScreen'
import SubjectsScreen from './components/SubjectsScreen'
import GoalsScreen from './components/GoalsScreen'
import WeeklyTimetableSection from './components/WeeklyTimetableSection'
import AuthScreen from './components/AuthScreen'
import { getAssistantLoadingMessage } from './utils/assistantLoading'
import { getKolkataDateTimeInfo, getSessionTimeStatus } from './utils/timetable'
import './App.css'

const navItems = [
  { id: 'dashboard', label: 'Dashboard', icon: '▦' },
  { id: 'attendance', label: 'Attendance', icon: '◷' },
  { id: 'materials', label: 'Materials', icon: '▤' },
  { id: 'assistant', label: 'AI Assistant', icon: '✦' },
  { id: 'timetable', label: 'Timetable', icon: '▦' },
  { id: 'subjects', label: 'Subjects', icon: '▣' },
  { id: 'goals', label: 'Goals', icon: '✓' },
]

function PageHeading({ title, description }) {
  return (
    <section className="page-heading">
      <h1>{title}</h1>
      <p>{description}</p>
    </section>
  )
}


function DashboardScreen({
  dashboard,
  loading,
  error,
  onQuickAsk,
  onNavigate,
}) {
  const [quickQuestion, setQuickQuestion] = useState('')
  const kolkataInfo = getKolkataDateTimeInfo()
  const attendance = dashboard?.attendance_summary || []
  const recordedSubjects = attendance.filter(
    subject => subject.status !== 'not_recorded'
  ).length

  const goals = dashboard?.pending_goals || []
  const schedule = dashboard?.today_schedule || []
  const events = dashboard?.upcoming_events || []

  const display = value => loading ? '--' : error ? '--' : value

  return (
    <>
      <section className="page-heading">
        <h1>Academic Overview</h1>
        <p>
          {dashboard
            ? `${dashboard.weekday} · ${dashboard.date}`
            : 'Welcome back. Let’s make today productive.'}
        </p>
      </section>

      <section className="focus-card">
        <div className="gold-label">✦ YOUR ACADEMIC FOCUS ✦</div>
        <h2>Consistency builds progress.</h2>
        <p>
          Stay focused on your priorities, keep track of your
          academic goals, and make every study session count.
        </p>
        <div className="focus-bottom">
          CAMPUSPILOT AI · YOUR ACADEMIC COMPANION
        </div>
      </section>

      <section className="stats">
        <div className="stat-card">
          <div className="stat-heading">
            <span>ATTENDANCE TRACKING</span>
            <span className="stat-icon">▤</span>
          </div>
          <h2>
            {display(attendance.length ? `${recordedSubjects}/${attendance.length}` : '--')}
          </h2>
          <small>Subjects with recorded attendance</small>
        </div>

        <div className="stat-card">
          <div className="stat-heading">
            <span>PENDING GOALS</span>
            <span className="stat-icon gold">◷</span>
          </div>
          <h2>{display(goals.length)}</h2>
          <small>Goals to complete</small>
        </div>

        <div className="stat-card">
          <div className="stat-heading">
            <span>TODAY'S CLASSES</span>
            <span className="stat-icon green">▦</span>
          </div>
          <h2>{display(schedule.length)}</h2>
          <small>Scheduled sessions</small>
        </div>

        <div className="stat-card">
          <div className="stat-heading">
            <span>UPCOMING EVENTS</span>
            <span className="stat-icon red">◇</span>
          </div>
          <h2>{display(events.length)}</h2>
          <small>Academic events</small>
        </div>
      </section>

      <section className="dashboard-grid">
        <div className="panel">
          <div className="panel-heading">
            <h3>Today's Schedule</h3>
            <span className="panel-tag">
              {dashboard?.weekday?.toUpperCase() || 'TIMETABLE'}
            </span>
          </div>

          {loading ? (
            <div className="empty-state">Loading schedule...</div>
          ) : error ? (
            <div className="empty-state">Could not load schedule.</div>
          ) : schedule.length === 0 ? (
            <div className="empty-state">No classes scheduled today.</div>
          ) : (
            <div className="schedule-list">
              {schedule.map(session => {
                const timeStatus = getSessionTimeStatus(
                  session,
                  dashboard?.weekday || kolkataInfo.weekday,
                  kolkataInfo
                )
                return (
                  <div className="schedule-item" key={session.id}>
                    <div>
                      <strong>{session.title}</strong>
                      <small>
                        {session.start_time} - {session.end_time}
                        {' · '}Room {session.location || 'TBA'}
                      </small>
                    </div>
                    <div className="schedule-item-badges">
                      <span className="schedule-type">
                        {session.entry_type}
                      </span>
                      <span className={`tt-status-badge ${timeStatus}`}>
                        {timeStatus}
                      </span>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          <div className="panel-footer-link">
            <button
              type="button"
              className="view-full-link"
              onClick={() => onNavigate('timetable')}
            >
              View Full Timetable →
            </button>
          </div>
        </div>

        <div className="panel assistant-panel">
          <div className="panel-heading">
            <h3>Ask CampusPilot</h3>
            <span className="ai-status">● AI ASSISTANT</span>
          </div>
          <p>Your personal exam preparation assistant.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const trimmed = quickQuestion.trim()
              if (!trimmed) return
              setQuickQuestion('')
              onQuickAsk(trimmed)
            }}
          >
            <input
              type="text"
              value={quickQuestion}
              onChange={(e) => setQuickQuestion(e.target.value)}
              placeholder="Ask something about your studies..."
            />
            <button
              type="submit"
              className="ask-button"
              disabled={!quickQuestion.trim()}
            >
              Ask AI Assistant
            </button>
          </form>
        </div>
      </section>

      {error && (
        <p className="api-error">
          Dashboard connection failed: {error}
        </p>
      )}
    </>
  )
}


function TimetableScreen({ timetable, subjects, loading, error }) {
  return (
    <>
      <PageHeading
        title="Timetable"
        description="Keep track of your classes and daily schedule."
      />

      <WeeklyTimetableSection
        timetable={timetable}
        subjects={subjects}
        loading={loading}
        error={error}
      />
    </>
  )
}

function isStandaloneMode() {
  if (typeof window === 'undefined') return false
  return (
    window.matchMedia?.('(display-mode: standalone)')?.matches ||
    window.navigator.standalone === true
  )
}

function App() {
  const [authChecking, setAuthChecking] = useState(true)
  const [currentStudent, setCurrentStudent] = useState(null)
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  )
  const [installPromptEvent, setInstallPromptEvent] = useState(null)
  const [isStandalone, setIsStandalone] = useState(isStandaloneMode)
  const [showInstallHelp, setShowInstallHelp] = useState(false)
  const [swUpdateFn, setSwUpdateFn] = useState(null)

  const [menuOpen, setMenuOpen] = useState(false)
  const [activePage, setActivePage] = useState('dashboard')

  const [dashboard, setDashboard] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [subjects, setSubjects] = useState([])
  const [timetable, setTimetable] = useState([])
  const [timetableLoading, setTimetableLoading] = useState(false)
  const [timetableError, setTimetableError] = useState('')
  const [assistantMessages, setAssistantMessages] = useState([])
  const [assistantSubjectId, setAssistantSubjectId] = useState('')
  const [assistantSending, setAssistantSending] = useState(false)
  const [assistantLoadingText, setAssistantLoadingText] = useState('CampusPilot is thinking...')
  const [assistantError, setAssistantError] = useState('')

  const touchStartX = useRef(0)

  const loadStudentWorkspace = useCallback(async (studentId) => {
    setLoading(true)
    setTimetableLoading(true)

    const [dashRes, subjRes, ttRes] = await Promise.allSettled([
      getStudentDashboard(studentId),
      getStudentSubjects(studentId),
      getStudentTimetable(studentId),
    ])

    if (dashRes.status === 'fulfilled') {
      setDashboard(dashRes.value)
      setError('')
    } else {
      setError(dashRes.reason?.message || 'Unable to connect to backend')
    }

    if (subjRes.status === 'fulfilled') {
      setSubjects(subjRes.value)
    }

    if (ttRes.status === 'fulfilled') {
      setTimetable(ttRes.value)
      setTimetableError('')
    } else {
      setTimetableError(ttRes.reason?.message || 'Unable to load timetable')
    }

    setLoading(false)
    setTimetableLoading(false)
  }, [])

  useEffect(() => {
    let active = true
    getCurrentStudent()
      .then((student) => {
        if (!active) return
        setCurrentStudent(student)
        return loadStudentWorkspace(student.id)
      })
      .catch(() => {
        if (!active) return
        setCurrentStudent(null)
      })
      .finally(() => {
        if (active) setAuthChecking(false)
      })
    return () => {
      active = false
    }
  }, [loadStudentWorkspace])

  useEffect(() => {
    function handleSessionExpired() {
      setCurrentStudent(null)
      setDashboard(null)
      setSubjects([])
      setTimetable([])
      setTimetableError('')
      setAssistantMessages([])
      setAssistantSubjectId('')
      setAssistantError('Your session expired. Please sign in again.')
      setMenuOpen(false)
    }

    window.addEventListener('campuspilot:unauthorized', handleSessionExpired)
    return () => {
      window.removeEventListener('campuspilot:unauthorized', handleSessionExpired)
    }
  }, [])

  useEffect(() => {
    function handleOnline() {
      setIsOnline(true)
    }
    function handleOffline() {
      setIsOnline(false)
    }
    function handleBeforeInstallPrompt(e) {
      e.preventDefault()
      setInstallPromptEvent(e)
    }
    function handleAppInstalled() {
      setInstallPromptEvent(null)
      setIsStandalone(true)
      setShowInstallHelp(false)
    }
    function handleSwUpdate(e) {
      if (e.detail?.updateSW) {
        setSwUpdateFn(() => e.detail.updateSW)
      }
    }

    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)
    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
    window.addEventListener('appinstalled', handleAppInstalled)
    window.addEventListener('campuspilot:sw-update', handleSwUpdate)

    return () => {
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
      window.removeEventListener('appinstalled', handleAppInstalled)
      window.removeEventListener('campuspilot:sw-update', handleSwUpdate)
    }
  }, [])

  async function handleInstallClick() {
    if (installPromptEvent) {
      installPromptEvent.prompt()
      try {
        const choice = await installPromptEvent.userChoice
        if (choice?.outcome === 'accepted') {
          setInstallPromptEvent(null)
        }
      } catch {
        // Ignore prompt dismissal errors
      }
      return
    }
    setShowInstallHelp((prev) => !prev)
  }

  function handleAuthenticated(student) {
    setCurrentStudent(student)
    setActivePage('dashboard')
    setAssistantMessages([])
    setAssistantSubjectId('')
    setAssistantError('')
    loadStudentWorkspace(student.id)
  }

  async function handleLogout() {
    try {
      await logoutStudent()
    } catch {
      // Clear local session state even if network fails
    }
    setCurrentStudent(null)
    setDashboard(null)
    setSubjects([])
    setTimetable([])
    setTimetableError('')
    setAssistantMessages([])
    setAssistantSubjectId('')
    setAssistantError('')
    setMenuOpen(false)
  }

  async function handleAskAssistant(questionText) {
    if (!currentStudent) return
    const userMessage = {
      id: `user-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      role: 'user',
      content: questionText,
    }

    setAssistantMessages((prev) => [...prev, userMessage])
    setAssistantLoadingText(
      getAssistantLoadingMessage(questionText, assistantSubjectId)
    )
    setAssistantSending(true)
    setAssistantError('')

    try {
      const result = await askAssistant(currentStudent.id, {
        question: questionText,
        subject_id: assistantSubjectId ? Number(assistantSubjectId) : null,
      })

      const assistantMessage = {
        id: `assistant-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        role: 'assistant',
        content: result.answer,
        responseType: result.response_type || 'rag',
        grounded: result.grounded,
        sources: result.sources || [],
        decision: result.decision || null,
      }
      setAssistantMessages((prev) => [...prev, assistantMessage])
    } catch (err) {
      setAssistantError(err.message || 'Failed to reach AI Assistant')
    } finally {
      setAssistantSending(false)
    }
  }

  function handleQuickAsk(questionText) {
    setActivePage('assistant')
    setMenuOpen(false)
    handleAskAssistant(questionText)
  }
  const activeTitle =
    navItems.find(item => item.id === activePage)?.label || 'Dashboard'

  function navigateTo(page) {
    setActivePage(page)
    setMenuOpen(false)
  }

  function handleTouchStart(e) {
    touchStartX.current = e.touches[0].clientX
  }

  function handleTouchEnd(e) {
    const endX = e.changedTouches[0].clientX
    const difference = endX - touchStartX.current

    if (touchStartX.current < 35 && difference > 70) {
      setMenuOpen(true)
    }

    if (menuOpen && difference < -70) {
      setMenuOpen(false)
    }
  }

 function renderPage() {
  switch (activePage) {
    case 'dashboard':
      return (
        <DashboardScreen
          dashboard={dashboard}
          loading={loading}
          error={error}
          onQuickAsk={handleQuickAsk}
          onNavigate={navigateTo}
        />
      )

    case 'attendance':
      return (
        <AttendanceScreen
          studentId={currentStudent.id}
          onAttendanceUpdated={() => loadStudentWorkspace(currentStudent.id)}
        />
      )

    case 'materials':
      return <StudyMaterialsScreen studentId={currentStudent.id} />

    case 'assistant':
      return (
        <AssistantScreen
          subjects={subjects}
          messages={assistantMessages}
          selectedSubjectId={assistantSubjectId}
          onSubjectChange={setAssistantSubjectId}
          onSendMessage={handleAskAssistant}
          onClearChat={() => {
            setAssistantMessages([])
            setAssistantError('')
          }}
          sending={assistantSending}
          loadingText={assistantLoadingText}
          error={assistantError}
        />
      )

    case 'timetable':
      return (
        <TimetableScreen
          timetable={timetable}
          subjects={subjects}
          loading={timetableLoading}
          error={timetableError}
        />
      )

    case 'subjects':
      return <SubjectsScreen studentId={currentStudent.id} />

    case 'goals':
      return (
        <GoalsScreen
          studentId={currentStudent.id}
          onGoalsUpdated={() => loadStudentWorkspace(currentStudent.id)}
        />
      )

    default:
      return (
        <DashboardScreen
          dashboard={dashboard}
          loading={loading}
          error={error}
          onQuickAsk={handleQuickAsk}
          onNavigate={navigateTo}
        />
      )
  }
}

  if (authChecking) {
    return (
      <div className="auth-shell">
        <div className="auth-loading">Checking session...</div>
      </div>
    )
  }

  if (!currentStudent) {
    return (
      <>
        {!isOnline && (
          <div className="pwa-banner offline">
            You are offline. Connect to your CampusPilot server to sign in.
          </div>
        )}
        <AuthScreen onAuthenticated={handleAuthenticated} />
      </>
    )
  }

  const studentInitial = (currentStudent.name || 'S').trim().charAt(0).toUpperCase()

  return (
    <div
      className="app"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
    >
      {menuOpen && (
        <div
          className="menu-overlay"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-logo">CP</div>
          <div>
            <h2>CampusPilot</h2>
            <small>ACADEMIC OS</small>
          </div>

          <button
            className="close-menu"
            onClick={() => setMenuOpen(false)}
            aria-label="Close navigation"
          >
            ✕
          </button>
        </div>

        <nav className="side-nav">
          {navItems.map(item => (
            <a
              key={item.id}
              href="#"
              className={activePage === item.id ? 'active' : ''}
              onClick={e => {
                e.preventDefault()
                navigateTo(item.id)
              }}
            >
              {item.icon} {item.label}
            </a>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot"></span>
          CampusPilot is ready
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="menu-button"
              onClick={() => setMenuOpen(!menuOpen)}
              aria-label="Toggle navigation"
            >
              ☰
            </button>

            <h3>{activeTitle}</h3>
          </div>

          <div className="topbar-right">
            {!isStandalone && (
              <button
                type="button"
                className="install-app-btn"
                onClick={handleInstallClick}
              >
                {installPromptEvent ? 'Install App' : 'Install'}
              </button>
            )}
            <span>{currentStudent.name}</span>
            <button
              type="button"
              className="logout-btn"
              onClick={handleLogout}
            >
              Log Out
            </button>
            <div className="profile">{studentInitial}</div>
          </div>
        </header>

        {!isOnline && (
          <div className="pwa-banner offline">
            Offline mode — live attendance, materials, and AI assistant require a connection to your CampusPilot server.
          </div>
        )}

        {swUpdateFn && (
          <div className="pwa-banner update">
            <span>A new version of CampusPilot is ready.</span>
            <button
              type="button"
              className="pwa-update-btn"
              onClick={() => swUpdateFn(true)}
            >
              Reload
            </button>
          </div>
        )}

        {showInstallHelp && !isStandalone && (
          <div className="pwa-banner install-help">
            <span>
              To install on Android/iOS: open your browser menu (⋮ or Share) and tap{' '}
              <strong>Install app</strong> or <strong>Add to Home screen</strong>.
            </span>
            <button
              type="button"
              className="pwa-update-btn"
              onClick={() => setShowInstallHelp(false)}
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="dashboard-content">
          {renderPage()}
        </div>
      </main>

      <nav className="bottom-nav">
        {navItems.map(item => (
          <a
            key={item.id}
            href="#"
            className={activePage === item.id ? 'active' : ''}
            onClick={e => {
              e.preventDefault()
              navigateTo(item.id)
            }}
          >
            <span>{item.icon}</span>
            {item.id === 'dashboard' ? 'Home' : item.label}
          </a>
        ))}
      </nav>
    </div>
  )
}

export default App

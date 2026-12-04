const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL || '')
  .trim()
  .replace(/\/+$/, '')

let inMemoryCsrfToken = ''

function readCsrfCookie() {
  if (typeof document === 'undefined') return ''
  const match = document.cookie
    .split('; ')
    .find((row) => row.startsWith('campuspilot_csrf='))
  return match ? decodeURIComponent(match.split('=')[1]) : ''
}

function getCsrfToken() {
  return inMemoryCsrfToken || readCsrfCookie()
}

function setCsrfToken(token) {
  inMemoryCsrfToken = token || ''
}

async function requestJson(url, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const headers = { ...(options.headers || {}) }

  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = getCsrfToken()
    if (csrf) {
      headers['X-CSRF-Token'] = csrf
    }
  }

  let response
  try {
    response = await fetch(url, {
      ...options,
      headers,
      credentials: 'include',
    })
  } catch {
    throw new Error(
      'Unable to reach CampusPilot server. Check that your connection and backend are online.'
    )
  }

  if (!response.ok) {
    if (
      response.status === 401 &&
      typeof window !== 'undefined' &&
      !url.endsWith('/auth/login') &&
      !url.endsWith('/auth/register') &&
      !url.endsWith('/auth/me')
    ) {
      setCsrfToken('')
      window.dispatchEvent(new CustomEvent('campuspilot:unauthorized'))
    }
    let detail = `API request failed: ${response.status}`
    try {
      const body = await response.json()
      if (body?.detail) {
        detail = Array.isArray(body.detail)
          ? body.detail.map((item) => item.msg || String(item)).join(', ')
          : body.detail
      }
    } catch {
      // Ignore non-JSON error responses
    }
    const err = new Error(detail)
    err.status = response.status
    throw err
  }
  return await response.json()
}

export async function getCurrentStudent() {
  const data = await requestJson(`${API_BASE_URL}/auth/me`)
  if (data?.csrf_token) setCsrfToken(data.csrf_token)
  return data
}

export async function loginStudent(payload) {
  const data = await requestJson(`${API_BASE_URL}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (data?.csrf_token) setCsrfToken(data.csrf_token)
  return data
}

export async function registerStudent(payload) {
  const data = await requestJson(`${API_BASE_URL}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (data?.csrf_token) setCsrfToken(data.csrf_token)
  return data
}

export async function logoutStudent() {
  try {
    return await requestJson(`${API_BASE_URL}/auth/logout`, {
      method: 'POST',
    })
  } finally {
    setCsrfToken('')
  }
}

export async function getStudentDashboard(studentId) {
  return await requestJson(`${API_BASE_URL}/students/${studentId}/dashboard/`)
}

export async function getAttendanceSummary(studentId) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/attendance/summary`
  )
}

export async function getDailyAttendance(studentId, classDate) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/attendance/daily?class_date=${encodeURIComponent(classDate)}`
  )
}

export async function markHourlyAttendance(studentId, payload) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/attendance/daily/mark`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  )
}

export async function getStudentSubjects(studentId) {
  return await requestJson(`${API_BASE_URL}/students/${studentId}/subjects/`)
}

export async function getStudyMaterials(studentId) {
  return await requestJson(`${API_BASE_URL}/students/${studentId}/materials/`)
}

export function uploadStudyMaterial(studentId, subjectId, file, onProgress) {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('subject_id', String(subjectId))
    formData.append('file', file)

    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE_URL}/students/${studentId}/materials/upload`)
    xhr.withCredentials = true

    const csrf = getCsrfToken()
    if (csrf) {
      xhr.setRequestHeader('X-CSRF-Token', csrf)
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        const percent = Math.round((event.loaded / event.total) * 100)
        onProgress(percent)
      }
    }

    xhr.onload = () => {
      let body = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        // Ignore non-JSON responses
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body)
      } else {
        reject(new Error(body?.detail || `Upload failed: ${xhr.status}`))
      }
    }

    xhr.onerror = () => {
      reject(new Error('Network error while uploading PDF'))
    }

    xhr.send(formData)
  })
}

export async function deleteStudyMaterial(studentId, materialId) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/materials/${materialId}`,
    { method: 'DELETE' }
  )
}

export async function askAssistant(studentId, payload) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/assistant/ask`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  )
}

export async function getStudentGoals(studentId) {
  return await requestJson(`${API_BASE_URL}/students/${studentId}/goals/`)
}

export async function updateGoalCompletion(studentId, goalId, completed) {
  return await requestJson(
    `${API_BASE_URL}/students/${studentId}/goals/${goalId}/completion`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ completed: Boolean(completed) }),
    }
  )
}

export async function getStudentTimetable(studentId) {
  return await requestJson(`${API_BASE_URL}/students/${studentId}/timetable/`)
}

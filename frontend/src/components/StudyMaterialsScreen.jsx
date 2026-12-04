import { useState, useEffect, useCallback } from 'react'
import {
  deleteStudyMaterial,
  getStudentSubjects,
  getStudyMaterials,
  uploadStudyMaterial,
} from '../api'

function formatUploadDate(isoString) {
  if (!isoString) return 'Unknown date'
  const dt = new Date(isoString)
  if (Number.isNaN(dt.getTime())) return isoString
  return dt.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

function formatFileSize(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function StudyMaterialsScreen({ studentId = 4 }) {
  const [subjects, setSubjects] = useState([])
  const [materials, setMaterials] = useState([])
  const [selectedSubjectId, setSelectedSubjectId] = useState('')
  const [selectedFile, setSelectedFile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [removingId, setRemovingId] = useState(null)
  const [error, setError] = useState('')
  const [statusMessage, setStatusMessage] = useState('')

  const refreshMaterials = useCallback(async () => {
    const [subjectList, materialList] = await Promise.all([
      getStudentSubjects(studentId),
      getStudyMaterials(studentId),
    ])
    setSubjects(subjectList)
    setMaterials(materialList)
    setSelectedSubjectId((prev) => {
      if (prev) return prev
      return subjectList.length > 0 ? String(subjectList[0].id) : ''
    })
  }, [studentId])

  useEffect(() => {
    let active = true
    Promise.all([getStudentSubjects(studentId), getStudyMaterials(studentId)])
      .then(([subjectList, materialList]) => {
        if (!active) return
        setSubjects(subjectList)
        setMaterials(materialList)
        if (subjectList.length > 0) {
          setSelectedSubjectId(String(subjectList[0].id))
        }
        setError('')
      })
      .catch((err) => {
        if (!active) return
        setError(err.message || 'Unable to load study materials')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [studentId])

  async function handleUpload(e) {
    e.preventDefault()
    if (!selectedSubjectId) {
      setError('Please select a subject for this PDF.')
      return
    }
    if (!selectedFile) {
      setError('Please choose a PDF file to upload.')
      return
    }

    try {
      setUploading(true)
      setUploadProgress(0)
      setError('')
      setStatusMessage('')

      const result = await uploadStudyMaterial(
        studentId,
        Number(selectedSubjectId),
        selectedFile,
        (pct) => setUploadProgress(pct)
      )

      await refreshMaterials()
      setSelectedFile(null)
      const fileInput = document.getElementById('study-pdf-input')
      if (fileInput) {
        fileInput.value = ''
      }

      if (result.status === 'failed') {
        setError(result.error_message || 'PDF processing failed.')
      } else {
        setStatusMessage(
          `Indexed "${result.document_name}" (${result.page_count} pages, ${result.chunk_count} chunks).`
        )
      }
    } catch (err) {
      setError(err.message || 'Failed to upload PDF')
    } finally {
      setUploading(false)
      setUploadProgress(0)
    }
  }

  async function handleRemove(material) {
    if (removingId !== null) return
    try {
      setRemovingId(material.id)
      setError('')
      setStatusMessage('')
      await deleteStudyMaterial(studentId, material.id)
      await refreshMaterials()
      setStatusMessage(`Removed "${material.document_name}" from your library and index.`)
    } catch (err) {
      setError(err.message || 'Failed to remove document')
    } finally {
      setRemovingId(null)
    }
  }

  const materialsBySubject = subjects.map((subject) => ({
    subject,
    docs: materials.filter((m) => m.subject_id === subject.id),
  }))

  const indexedCount = materials.filter((m) => m.status === 'indexed').length
  const totalChunks = materials.reduce((sum, m) => sum + (m.chunk_count || 0), 0)

  return (
    <>
      <section className="page-heading">
        <h1>Study Materials</h1>
        <p>
          Upload subject PDFs to power CampusPilot&apos;s RAG knowledge base.
        </p>
      </section>

      <section className="attendance-overview-pills">
        <div className="pill-stat">
          <span className="pill-label">DOCUMENTS</span>
          <strong className="pill-value">{loading ? '--' : materials.length}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">INDEXED</span>
          <strong className="pill-value green">{loading ? '--' : indexedCount}</strong>
        </div>
        <div className="pill-stat">
          <span className="pill-label">CHUNKS</span>
          <strong className="pill-value">{loading ? '--' : totalChunks}</strong>
        </div>
      </section>

      <section className="panel materials-upload-panel">
        <div className="panel-heading">
          <h3>Upload Academic PDF</h3>
          <span className="panel-tag">FAISS + MINILM</span>
        </div>

        <form className="materials-form" onSubmit={handleUpload}>
          <div className="form-field">
            <label htmlFor="study-subject-select">Subject</label>
            <select
              id="study-subject-select"
              value={selectedSubjectId}
              onChange={(e) => setSelectedSubjectId(e.target.value)}
              disabled={uploading || subjects.length === 0}
            >
              {subjects.length === 0 ? (
                <option value="">No subjects available</option>
              ) : (
                subjects.map((subj) => (
                  <option key={subj.id} value={subj.id}>
                    {subj.name} {subj.subject_code ? `(${subj.subject_code})` : ''}
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="study-pdf-input">PDF Document</label>
            <input
              id="study-pdf-input"
              type="file"
              accept=".pdf,application/pdf"
              disabled={uploading}
              onChange={(e) => {
                setSelectedFile(e.target.files?.[0] || null)
                setError('')
                setStatusMessage('')
              }}
            />
          </div>

          {uploading && (
            <div className="upload-progress-box">
              <div className="upload-progress-label">
                <span>
                  {uploadProgress < 100
                    ? `Uploading PDF... ${uploadProgress}%`
                    : 'Extracting text, chunking & updating FAISS index...'}
                </span>
              </div>
              <div className="att-progress-track">
                <div
                  className="att-progress-fill safe"
                  style={{ width: `${Math.max(uploadProgress, 8)}%` }}
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            className="ask-button"
            disabled={uploading || !selectedFile || !selectedSubjectId}
          >
            {uploading ? 'Processing PDF...' : 'Upload & Index PDF'}
          </button>
        </form>

        {error && <p className="api-error">{error}</p>}
        {statusMessage && <p className="materials-success">{statusMessage}</p>}
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h3>Library by Subject</h3>
          <span className="panel-tag">KNOWLEDGE BASE</span>
        </div>

        {loading ? (
          <div className="empty-state">Loading study materials...</div>
        ) : materials.length === 0 ? (
          <div className="empty-state">
            No PDFs uploaded yet. Upload your first subject document above.
          </div>
        ) : (
          <div className="materials-groups">
            {materialsBySubject
              .filter((group) => group.docs.length > 0)
              .map(({ subject, docs }) => (
                <div className="material-subject-group" key={subject.id}>
                  <div className="material-group-header">
                    <h4>{subject.name}</h4>
                    <span className="subject-code-tag">
                      {subject.subject_code || 'SUBJ'} · {docs.length}{' '}
                      {docs.length === 1 ? 'file' : 'files'}
                    </span>
                  </div>

                  <div className="material-cards">
                    {docs.map((doc) => {
                      const isIndexed = doc.status === 'indexed'
                      const isFailed = doc.status === 'failed'
                      const isRemoving = removingId === doc.id

                      return (
                        <div className="material-card" key={doc.id}>
                          <div className="material-card-main">
                            <div className="material-title-row">
                              <strong className="material-name">
                                {doc.document_name}
                              </strong>
                              <span
                                className={`status-badge ${
                                  isIndexed ? 'safe' : isFailed ? 'below' : 'neutral'
                                }`}
                              >
                                {doc.status.toUpperCase()}
                              </span>
                            </div>

                            <small className="material-meta">
                              Uploaded {formatUploadDate(doc.uploaded_at)} ·{' '}
                              {formatFileSize(doc.file_size)}
                              {isIndexed
                                ? ` · ${doc.page_count} pages · ${doc.chunk_count} chunks`
                                : ''}
                            </small>

                            {isFailed && doc.error_message && (
                              <small className="material-error-text">
                                Error: {doc.error_message}
                              </small>
                            )}
                          </div>

                          <button
                            type="button"
                            className="remove-material-btn"
                            disabled={isRemoving || uploading}
                            onClick={() => handleRemove(doc)}
                          >
                            {isRemoving ? 'Removing...' : 'Remove'}
                          </button>
                        </div>
                      )
                    })}
                  </div>
                </div>
              ))}
          </div>
        )}
      </section>
    </>
  )
}

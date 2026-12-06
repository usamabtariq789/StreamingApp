import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CheckCircle2, Lock, UploadCloud } from 'lucide-react'
import {
  completeVideoUpload,
  initVideoUpload,
  uploadVideoToSasUrl,
} from '../api/client'
import { useAuth } from '../auth/AuthContext'

const MAX_MB = 50
const MAX_BYTES = MAX_MB * 1024 * 1024

export default function UploadPage() {
  const { isAuthenticated, authMode, loginEntra, getAuthHeaders } = useAuth()
  const navigate = useNavigate()

  const [title, setTitle] = useState('')
  const [caption, setCaption] = useState('')
  const [tagsRaw, setTagsRaw] = useState('')
  const [file, setFile] = useState(null)
  const [progress, setProgress] = useState(0)
  const [stage, setStage] = useState('idle') // idle | uploading | finalizing | done | queued
  const [error, setError] = useState('')

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16 text-center">
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-8">
          <Lock className="mx-auto h-10 w-10 text-zinc-500" />
          <h1 className="mt-4 text-xl font-bold text-white">Sign in to Upload</h1>
          <p className="mt-2 text-sm text-zinc-400">
            Guests can browse and watch videos. Sign in to publish clips to ClipStream.
          </p>
          {authMode === 'jwt' ? (
            <Link
              to="/login"
              className="mt-5 inline-block rounded-lg bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
            >
              Sign in / Create Account
            </Link>
          ) : authMode === 'entra' ? (
            <button
              type="button"
              onClick={loginEntra}
              className="mt-5 rounded-lg bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
            >
              Sign in with Microsoft
            </button>
          ) : (
            <p className="mt-4 text-xs text-amber-300">
              Use the identity switcher in the top-right navbar to choose Alex Creator or Admin Mod.
            </p>
          )}
        </div>
      </div>
    )
  }

  const handleFileChange = (e) => {
    setError('')
    const selected = e.target.files?.[0]
    if (!selected) {
      setFile(null)
      return
    }
    if (!selected.type.startsWith('video/')) {
      setError('Please select a valid video file (MP4 or WebM).')
      setFile(null)
      return
    }
    if (selected.size > MAX_BYTES) {
      setError(`Video exceeds maximum allowed size of ${MAX_MB} MB.`)
      setFile(null)
      return
    }
    setFile(selected)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!file) {
      setError('Please choose a video file to upload.')
      return
    }
    setError('')
    setProgress(0)
    setStage('uploading')

    try {
      const headers = await getAuthHeaders()
      const tags = tagsRaw
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)

      const initRes = await initVideoUpload(
        {
          title: title.trim(),
          caption: caption.trim(),
          tags,
          filename: file.name,
          content_type: file.type || 'video/mp4',
          file_size_bytes: file.size,
        },
        headers
      )

      await uploadVideoToSasUrl(initRes.upload_url, file, (pct) => setProgress(pct))

      setStage('finalizing')
      const completed = await completeVideoUpload(initRes.video_id, headers)

      if (completed.status === 'processing') {
        setStage('queued')
        setTimeout(() => navigate('/my-videos'), 1200)
      } else {
        setStage('done')
        setTimeout(() => navigate('/'), 900)
      }
    } catch (err) {
      setError(err.message || 'Upload failed.')
      setStage('idle')
    }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-8">
      <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-6 shadow-xl">
        <h1 className="text-xl font-bold text-white">Upload Short Video</h1>
        <p className="mt-1 text-sm text-zinc-400">
          Direct-to-storage upload via short-lived SAS URL (max {MAX_MB} MB).
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-zinc-300">Title *</label>
            <input
              type="text"
              required
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Give your clip a catchy title"
              className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-white focus:border-rose-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-zinc-300">Caption</label>
            <textarea
              rows={3}
              maxLength={500}
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              placeholder="Describe what's happening..."
              className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-white focus:border-rose-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-zinc-300">
              Tags (comma separated)
            </label>
            <input
              type="text"
              value={tagsRaw}
              onChange={(e) => setTagsRaw(e.target.value)}
              placeholder="azure, cloud, demo"
              className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-white focus:border-rose-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-zinc-300">Video File *</label>
            <label className="mt-1 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-700 bg-zinc-950/60 px-4 py-6 text-center transition hover:border-rose-500">
              <UploadCloud className="h-8 w-8 text-zinc-400" />
              <span className="mt-2 text-sm font-medium text-zinc-200">
                {file ? file.name : 'Click to select MP4 or WebM video'}
              </span>
              {file && (
                <span className="mt-1 text-xs text-zinc-500">
                  {(file.size / (1024 * 1024)).toFixed(2)} MB
                </span>
              )}
              <input
                type="file"
                accept="video/mp4,video/webm,video/*"
                onChange={handleFileChange}
                className="hidden"
              />
            </label>
          </div>

          {stage !== 'idle' && (
            <div className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-950 p-3">
              <div className="flex items-center justify-between text-xs text-zinc-300">
                <span>
                  {stage === 'uploading' && 'Uploading directly to storage...'}
                  {stage === 'finalizing' && 'Finalizing video metadata...'}
                  {stage === 'done' && 'Published! Redirecting to feed...'}
                  {stage === 'queued' && 'Queued for FFmpeg processing! Redirecting to My Videos...'}
                </span>
                <span className="font-semibold">{progress}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full bg-gradient-to-r from-rose-500 to-cyan-400 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
              {(stage === 'done' || stage === 'queued') && (
                <div className="flex items-center gap-1.5 text-xs text-emerald-400">
                  <CheckCircle2 className="h-4 w-4" />
                  {stage === 'queued' ? 'Queued for media conversion!' : 'Upload complete!'}
                </div>
              )}
            </div>
          )}

          {error && (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={stage !== 'idle'}
            className="w-full rounded-lg bg-rose-600 py-2.5 text-sm font-semibold text-white transition hover:bg-rose-500 disabled:opacity-50"
          >
            {stage === 'idle' ? 'Publish Clip' : 'Uploading...'}
          </button>
        </form>
      </div>
    </div>
  )
}

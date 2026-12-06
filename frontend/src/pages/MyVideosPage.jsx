import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Lock, Trash2, Upload } from 'lucide-react'
import { deleteVideo, fetchVideos } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import ConfirmModal from '../components/ConfirmModal'

export default function MyVideosPage() {
  const { isAuthenticated, authMode, getAuthHeaders, user } = useAuth()
  const [videos, setVideos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [videoToDelete, setVideoToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const loadMine = useCallback(async () => {
    if (!isAuthenticated) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      const data = await fetchVideos({ mine: true }, headers)
      setVideos(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [getAuthHeaders, isAuthenticated, user])

  useEffect(() => {
    loadMine()
  }, [loadMine])

  const handleConfirmDelete = async () => {
    if (!videoToDelete) return
    setDeleting(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      await deleteVideo(videoToDelete.id, headers)
      setVideos((prev) => prev.filter((v) => v.id !== videoToDelete.id))
      setVideoToDelete(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setDeleting(false)
    }
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16 text-center">
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-8">
          <Lock className="mx-auto h-10 w-10 text-zinc-500" />
          <h1 className="mt-4 text-xl font-bold text-white">Sign in required</h1>
          <p className="mt-2 text-sm text-zinc-400">
            Sign in to view and manage your uploaded videos.
          </p>
          {authMode === 'jwt' && (
            <Link
              to="/login"
              className="mt-5 inline-block rounded-lg bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
            >
              Sign in / Create Account
            </Link>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white">My Videos</h1>
          <p className="text-sm text-zinc-400">Manage clips uploaded by {user?.name}.</p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-rose-500"
        >
          <Upload className="h-4 w-4" />
          New Clip
        </Link>
      </div>

      {loading ? (
        <p className="text-sm text-zinc-400">Loading your videos...</p>
      ) : error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </p>
      ) : videos.length === 0 ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-400">
          You have not uploaded any videos yet.
        </div>
      ) : (
        <div className="space-y-3">
          {videos.map((v) => (
            <div
              key={v.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-zinc-800 bg-zinc-900/70 p-4"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <h2 className="truncate font-semibold text-white">{v.title}</h2>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      v.status === 'published'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : 'bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {v.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-zinc-400">
                  {v.likes_count} likes · {v.comments_count} comments ·{' '}
                  {new Date(v.created_at).toLocaleString()}
                </p>
              </div>

              <button
                type="button"
                onClick={() => setVideoToDelete(v)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-rose-500/50 hover:text-rose-400"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </button>
            </div>
          ))}
        </div>
      )}

      <ConfirmModal
        open={Boolean(videoToDelete)}
        title="Delete Video"
        message={
          videoToDelete
            ? `Are you sure you want to permanently delete "${videoToDelete.title}"? This action cannot be undone.`
            : ''
        }
        loading={deleting}
        onCancel={() => setVideoToDelete(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  )
}

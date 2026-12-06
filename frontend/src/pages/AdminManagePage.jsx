import { useCallback, useEffect, useState } from 'react'
import { MessageCircle, Search, Shield, Trash2, Users } from 'lucide-react'
import {
  deleteVideo,
  deleteVideoComment,
  fetchAdminUsers,
  fetchVideoDetail,
  fetchVideos,
} from '../api/client'
import { useAuth } from '../auth/AuthContext'
import ConfirmModal from '../components/ConfirmModal'

export default function AdminManagePage() {
  const { isAdmin, getAuthHeaders, user } = useAuth()
  const [creators, setCreators] = useState([])
  const [selectedCreatorId, setSelectedCreatorId] = useState('')
  const [userFilter, setUserFilter] = useState('')
  const [videoSearch, setVideoSearch] = useState('')
  const [videos, setVideos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [expandedComments, setExpandedComments] = useState({})
  const [videoToDelete, setVideoToDelete] = useState(null)
  const [commentToDelete, setCommentToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const loadData = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      const [usersData, videosData] = await Promise.all([
        fetchAdminUsers(headers),
        fetchVideos(
          {
            allVideos: true,
            creatorId: selectedCreatorId,
            q: videoSearch,
          },
          headers
        ),
      ])
      setCreators(usersData)
      setVideos(videosData)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [getAuthHeaders, isAdmin, selectedCreatorId, videoSearch, user])

  useEffect(() => {
    loadData()
  }, [loadData])

  const toggleComments = async (videoId) => {
    if (expandedComments[videoId]) {
      setExpandedComments((prev) => {
        const next = { ...prev }
        delete next[videoId]
        return next
      })
      return
    }
    try {
      const headers = await getAuthHeaders()
      const detail = await fetchVideoDetail(videoId, headers)
      setExpandedComments((prev) => ({ ...prev, [videoId]: detail.comments || [] }))
    } catch (err) {
      setError(err.message)
    }
  }

  const handleConfirmDeleteVideo = async () => {
    if (!videoToDelete) return
    setDeleting(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      await deleteVideo(videoToDelete.id, headers)
      setVideos((prev) => prev.filter((v) => v.id !== videoToDelete.id))
      setCreators((prev) =>
        prev
          .map((c) =>
            c.id === videoToDelete.creator_id
              ? { ...c, videos_count: Math.max(0, c.videos_count - 1) }
              : c
          )
          .filter((c) => c.videos_count > 0)
      )
      setVideoToDelete(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setDeleting(false)
    }
  }

  const handleConfirmDeleteComment = async () => {
    if (!commentToDelete) return
    setDeleting(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      await deleteVideoComment(commentToDelete.videoId, commentToDelete.comment.id, headers)
      setExpandedComments((prev) => ({
        ...prev,
        [commentToDelete.videoId]: (prev[commentToDelete.videoId] || []).filter(
          (c) => c.id !== commentToDelete.comment.id
        ),
      }))
      setVideos((prev) =>
        prev.map((v) =>
          v.id === commentToDelete.videoId
            ? { ...v, comments_count: Math.max(0, v.comments_count - 1) }
            : v
        )
      )
      setCommentToDelete(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setDeleting(false)
    }
  }

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16 text-center">
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-8">
          <Shield className="mx-auto h-10 w-10 text-amber-400" />
          <h1 className="mt-4 text-xl font-bold text-white">Admin Access Required</h1>
          <p className="mt-2 text-sm text-zinc-400">
            Only users with the Admin role can view all users and moderate content.
          </p>
        </div>
      </div>
    )
  }

  const filteredCreators = creators.filter((c) => {
    if (!userFilter.trim()) return true
    const needle = userFilter.trim().toLowerCase()
    return c.name.toLowerCase().includes(needle) || c.id.toLowerCase().includes(needle)
  })

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold text-white">
            <Shield className="h-5 w-5 text-amber-400" />
            Admin Content Management
          </h1>
          <p className="text-sm text-zinc-400">
            Filter users and moderate uploaded videos or comments across ClipStream.
          </p>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-[260px_1fr]">
        <aside className="space-y-3 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-4 self-start">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Users className="h-4 w-4 text-cyan-400" />
            Users ({creators.length})
          </div>

          <input
            type="text"
            value={userFilter}
            onChange={(e) => setUserFilter(e.target.value)}
            placeholder="Filter users..."
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-100 placeholder-zinc-500 focus:border-rose-500 focus:outline-none"
          />

          <div className="space-y-1 max-h-80 overflow-y-auto pr-1">
            <button
              type="button"
              onClick={() => setSelectedCreatorId('')}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                selectedCreatorId === ''
                  ? 'bg-rose-600 text-white'
                  : 'text-zinc-300 hover:bg-zinc-800'
              }`}
            >
              <span>All Users</span>
              <span>{creators.reduce((acc, item) => acc + item.videos_count, 0)}</span>
            </button>

            {filteredCreators.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedCreatorId(c.id)}
                className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                  selectedCreatorId === c.id
                    ? 'bg-rose-600 text-white'
                    : 'text-zinc-300 hover:bg-zinc-800'
                }`}
              >
                <span className="truncate pr-2">{c.name}</span>
                <span className="rounded-full bg-zinc-950/60 px-2 py-0.5 text-[11px]">
                  {c.videos_count}
                </span>
              </button>
            ))}
          </div>
        </aside>

        <section className="space-y-4">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
            <input
              type="text"
              value={videoSearch}
              onChange={(e) => setVideoSearch(e.target.value)}
              placeholder="Search videos by title, caption, or tag..."
              className="w-full rounded-xl border border-zinc-800 bg-zinc-900 py-2 pl-9 pr-4 text-sm text-zinc-100 placeholder-zinc-500 focus:border-rose-500 focus:outline-none"
            />
          </div>

          {error && (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
              {error}
            </p>
          )}

          {loading ? (
            <p className="text-sm text-zinc-400">Loading content...</p>
          ) : videos.length === 0 ? (
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-400">
              No videos found for this filter.
            </div>
          ) : (
            <div className="space-y-3">
              {videos.map((v) => {
                const videoComments = expandedComments[v.id]
                return (
                  <div
                    key={v.id}
                    className="rounded-xl border border-zinc-800 bg-zinc-900/70 p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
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
                          By <strong className="text-zinc-200">{v.creator_name}</strong> ({v.creator_id}) ·{' '}
                          {v.likes_count} likes · {v.comments_count} comments ·{' '}
                          {new Date(v.created_at).toLocaleString()}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => toggleComments(v.id)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
                        >
                          <MessageCircle className="h-3.5 w-3.5" />
                          Comments ({v.comments_count})
                        </button>
                        <button
                          type="button"
                          onClick={() => setVideoToDelete(v)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    </div>

                    {videoComments && (
                      <div className="border-t border-zinc-800 pt-3">
                        {videoComments.length === 0 ? (
                          <p className="text-xs text-zinc-500">No comments on this video.</p>
                        ) : (
                          <ul className="space-y-2">
                            {videoComments.map((c) => (
                              <li
                                key={c.id}
                                className="flex items-center justify-between gap-2 rounded-lg bg-zinc-950/70 px-3 py-2 text-xs"
                              >
                                <div>
                                  <span className="font-semibold text-zinc-200">
                                    {c.author_name}:{' '}
                                  </span>
                                  <span className="text-zinc-300">{c.text}</span>
                                </div>
                                <button
                                  type="button"
                                  onClick={() => setCommentToDelete({ videoId: v.id, comment: c })}
                                  className="text-zinc-500 hover:text-rose-400"
                                  title="Delete comment"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>
      </div>

      <ConfirmModal
        open={Boolean(videoToDelete)}
        title="Delete Video"
        message={
          videoToDelete
            ? `Are you sure you want to permanently delete "${videoToDelete.title}" by ${videoToDelete.creator_name}?`
            : ''
        }
        loading={deleting}
        onCancel={() => setVideoToDelete(null)}
        onConfirm={handleConfirmDeleteVideo}
      />

      <ConfirmModal
        open={Boolean(commentToDelete)}
        title="Delete Comment"
        message={
          commentToDelete
            ? `Delete comment "${commentToDelete.comment.text}" by ${commentToDelete.comment.author_name}?`
            : ''
        }
        loading={deleting}
        onCancel={() => setCommentToDelete(null)}
        onConfirm={handleConfirmDeleteComment}
      />
    </div>
  )
}

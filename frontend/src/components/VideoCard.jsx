import { useState } from 'react'
import { Heart, MessageCircle, Send, Trash2, User } from 'lucide-react'
import {
  addVideoComment,
  deleteVideoComment,
  fetchVideoDetail,
  toggleVideoLike,
} from '../api/client'
import { useAuth } from '../auth/AuthContext'

export default function VideoCard({ video, onTagClick, onUpdated }) {
  const { user, isAuthenticated, isAdmin, getAuthHeaders } = useAuth()
  const [likesCount, setLikesCount] = useState(video.likes_count)
  const [likedByMe, setLikedByMe] = useState(video.liked_by_me)
  const [commentsCount, setCommentsCount] = useState(video.comments_count)
  const [showComments, setShowComments] = useState(false)
  const [comments, setComments] = useState([])
  const [loadingComments, setLoadingComments] = useState(false)
  const [commentText, setCommentText] = useState('')
  const [submittingComment, setSubmittingComment] = useState(false)
  const [error, setError] = useState('')

  const handleToggleLike = async () => {
    setError('')
    if (!isAuthenticated) {
      setError('Sign in (or switch from Guest) to like videos.')
      return
    }
    try {
      const headers = await getAuthHeaders()
      const res = await toggleVideoLike(video.id, headers)
      setLikesCount(res.likes_count)
      setLikedByMe(res.liked_by_me)
      if (onUpdated) onUpdated(video.id, res)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleToggleComments = async () => {
    const next = !showComments
    setShowComments(next)
    if (next && comments.length === 0) {
      setLoadingComments(true)
      try {
        const headers = await getAuthHeaders()
        const detail = await fetchVideoDetail(video.id, headers)
        setComments(detail.comments || [])
        setCommentsCount(detail.comments_count)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoadingComments(false)
      }
    }
  }

  const handleAddComment = async (e) => {
    e.preventDefault()
    if (!commentText.trim()) return
    setError('')
    setSubmittingComment(true)
    try {
      const headers = await getAuthHeaders()
      const created = await addVideoComment(video.id, commentText.trim(), headers)
      setComments((prev) => [...prev, created])
      setCommentsCount((c) => c + 1)
      setCommentText('')
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmittingComment(false)
    }
  }

  const handleDeleteComment = async (commentId) => {
    setError('')
    try {
      const headers = await getAuthHeaders()
      await deleteVideoComment(video.id, commentId, headers)
      setComments((prev) => prev.filter((c) => c.id !== commentId))
      setCommentsCount((c) => Math.max(0, c - 1))
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <article className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/70 shadow-lg">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-800 text-zinc-300">
            <User className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">{video.creator_name}</p>
            <p className="text-xs text-zinc-500">
              {new Date(video.created_at).toLocaleDateString()}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {video.status !== 'published' && (
            <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-300">
              {video.status}
            </span>
          )}
        </div>
      </div>

      <div className="bg-black flex justify-center">
        {video.video_url ? (
          <video
            src={video.video_url}
            poster={video.thumbnail_url || undefined}
            controls
            playsInline
            preload="metadata"
            className="max-h-[540px] w-full object-contain"
          />
        ) : (
          <div className="flex h-64 w-full items-center justify-center text-sm text-zinc-500">
            Video unavailable ({video.status})
          </div>
        )}
      </div>

      <div className="space-y-3 p-4">
        <div>
          <h3 className="text-base font-semibold text-white">{video.title}</h3>
          {video.caption && <p className="mt-1 text-sm text-zinc-300">{video.caption}</p>}
          {video.tags?.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {video.tags.map((tag) => (
                <button
                  key={tag}
                  type="button"
                  onClick={() => onTagClick && onTagClick(tag)}
                  className="rounded-full bg-zinc-800 px-2.5 py-0.5 text-xs font-medium text-cyan-300 hover:bg-zinc-700"
                >
                  #{tag}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-4 pt-1">
          <button
            type="button"
            onClick={handleToggleLike}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium transition ${
              likedByMe
                ? 'bg-rose-500/20 text-rose-400 border border-rose-500/40'
                : 'bg-zinc-800 text-zinc-300 hover:bg-zinc-700'
            }`}
          >
            <Heart className={`h-4 w-4 ${likedByMe ? 'fill-current' : ''}`} />
            <span>{likesCount}</span>
          </button>

          <button
            type="button"
            onClick={handleToggleComments}
            className="inline-flex items-center gap-1.5 rounded-full bg-zinc-800 px-3 py-1.5 text-sm font-medium text-zinc-300 transition hover:bg-zinc-700"
          >
            <MessageCircle className="h-4 w-4" />
            <span>{commentsCount}</span>
          </button>
        </div>

        {error && (
          <p className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-3 py-2 text-xs text-rose-300">
            {error}
          </p>
        )}

        {showComments && (
          <div className="mt-3 space-y-3 border-t border-zinc-800 pt-3">
            {loadingComments ? (
              <p className="text-xs text-zinc-500">Loading comments...</p>
            ) : comments.length === 0 ? (
              <p className="text-xs text-zinc-500">No comments yet. Be the first!</p>
            ) : (
              <ul className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {comments.map((c) => {
                  const canDelComment =
                    isAuthenticated && (user?.id === c.author_id || isAdmin)
                  return (
                    <li
                      key={c.id}
                      className="flex items-start justify-between gap-2 rounded-lg bg-zinc-950/70 px-3 py-2 text-sm"
                    >
                      <div>
                        <span className="font-semibold text-zinc-200">{c.author_name}</span>
                        <p className="text-zinc-300">{c.text}</p>
                      </div>
                      {canDelComment && (
                        <button
                          type="button"
                          onClick={() => handleDeleteComment(c.id)}
                          title="Delete comment"
                          className="text-zinc-500 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}

            {isAuthenticated ? (
              <form onSubmit={handleAddComment} className="flex gap-2">
                <input
                  type="text"
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  placeholder="Write a comment..."
                  maxLength={500}
                  className="flex-1 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-1.5 text-sm text-zinc-100 placeholder-zinc-500 focus:border-rose-500 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={submittingComment || !commentText.trim()}
                  className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-rose-500 disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                </button>
              </form>
            ) : (
              <p className="text-xs text-zinc-500">Sign in to post a comment.</p>
            )}
          </div>
        )}
      </div>
    </article>
  )
}

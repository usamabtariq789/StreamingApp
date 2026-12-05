import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, Upload } from 'lucide-react'
import { fetchVideos } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import VideoCard from '../components/VideoCard'

export default function FeedPage({ searchQuery, onSearchChange }) {
  const { getAuthHeaders, user } = useAuth()
  const [videos, setVideos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadFeed = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const headers = await getAuthHeaders()
      const data = await fetchVideos({ q: searchQuery }, headers)
      setVideos(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [getAuthHeaders, searchQuery, user])

  useEffect(() => {
    loadFeed()
  }, [loadFeed])

  const handleDeleted = (videoId) => {
    setVideos((prev) => prev.filter((v) => v.id !== videoId))
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-6">
      {searchQuery && (
        <div className="mb-4 flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm">
          <span className="text-zinc-300">
            Filtering by: <strong className="text-white">{searchQuery}</strong>
          </span>
          <button
            type="button"
            onClick={() => onSearchChange('')}
            className="text-xs font-medium text-rose-400 hover:underline"
          >
            Clear
          </button>
        </div>
      )}

      {loading ? (
        <div className="py-16 text-center text-sm text-zinc-400">Loading clips...</div>
      ) : error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      ) : videos.length === 0 ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 px-6 py-16 text-center">
          <Film className="mx-auto h-10 w-10 text-zinc-600" />
          <h2 className="mt-3 text-base font-semibold text-white">No clips yet</h2>
          <p className="mt-1 text-sm text-zinc-400">
            {searchQuery
              ? 'No videos matched your search.'
              : 'Be the first to upload a short video to ClipStream.'}
          </p>
          <Link
            to="/upload"
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500"
          >
            <Upload className="h-4 w-4" />
            Upload a Video
          </Link>
        </div>
      ) : (
        <div className="space-y-6">
          {videos.map((video) => (
            <VideoCard
              key={video.id}
              video={video}
              onTagClick={(tag) => onSearchChange(tag)}
              onDeleted={handleDeleted}
            />
          ))}
        </div>
      )}
    </div>
  )
}

import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Film, LogIn, LogOut, Search, Shield, Upload, User, Video } from 'lucide-react'
import { DEV_IDENTITIES, useAuth } from '../auth/AuthContext'

export default function Navbar({ searchQuery, onSearchChange }) {
  const { authMode, user, isAuthenticated, isAdmin, selectDevIdentity, loginEntra, logout } = useAuth()
  const [localSearch, setLocalSearch] = useState(searchQuery || '')
  const location = useLocation()
  const navigate = useNavigate()

  const handleSearchSubmit = (e) => {
    e.preventDefault()
    onSearchChange(localSearch)
    if (location.pathname !== '/') {
      navigate('/')
    }
  }

  const currentDevKey = !user
    ? 'guest'
    : Object.entries(DEV_IDENTITIES).find(([, val]) => val?.id === user.id)?.[0] || 'user'

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2 text-lg font-bold tracking-tight text-white">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-tr from-rose-500 to-cyan-400 text-zinc-950">
              <Film className="h-4 w-4" />
            </span>
            <span>ClipStream</span>
          </Link>

          <nav className="flex items-center gap-1 text-sm font-medium">
            <Link
              to="/"
              className={`rounded-lg px-3 py-1.5 transition ${
                location.pathname === '/'
                  ? 'bg-zinc-800 text-white'
                  : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
              }`}
            >
              For You
            </Link>
            <Link
              to="/upload"
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                location.pathname === '/upload'
                  ? 'bg-zinc-800 text-white'
                  : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
              }`}
            >
              <Upload className="h-3.5 w-3.5" />
              Upload
            </Link>
            {isAuthenticated && (
              <Link
                to="/my-videos"
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                  location.pathname === '/my-videos'
                    ? 'bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
                }`}
              >
                <Video className="h-3.5 w-3.5" />
                My Videos
              </Link>
            )}
            {isAdmin && (
              <Link
                to="/manage"
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                  location.pathname === '/manage'
                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                    : 'text-amber-300/80 hover:bg-zinc-900 hover:text-amber-200'
                }`}
              >
                <Shield className="h-3.5 w-3.5" />
                Manage
              </Link>
            )}
          </nav>
        </div>

        <form onSubmit={handleSearchSubmit} className="relative flex-1 max-w-xs min-w-[180px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
          <input
            type="text"
            value={localSearch}
            onChange={(e) => {
              setLocalSearch(e.target.value)
              onSearchChange(e.target.value)
            }}
            placeholder="Search clips or #tags..."
            className="w-full rounded-full border border-zinc-800 bg-zinc-900 py-1.5 pl-9 pr-4 text-sm text-zinc-100 placeholder-zinc-500 focus:border-rose-500 focus:outline-none"
          />
        </form>

        <div className="flex items-center gap-2">
          {authMode === 'dev' ? (
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium ${
                  isAdmin
                    ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                    : isAuthenticated
                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                    : 'bg-zinc-800 text-zinc-400 border border-zinc-700'
                }`}
              >
                {isAdmin ? <Shield className="h-3 w-3" /> : <User className="h-3 w-3" />}
                {user ? `${user.role.toUpperCase()}` : 'GUEST'}
              </span>
              <select
                aria-label="Select Dev Identity"
                value={currentDevKey}
                onChange={(e) => selectDevIdentity(e.target.value)}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-rose-500 focus:outline-none"
              >
                <option value="guest">Guest (Read Only)</option>
                <option value="user">Alex Creator (User)</option>
                <option value="user2">Sam Viewer (User)</option>
                <option value="admin">Admin Mod (Admin)</option>
              </select>
            </div>
          ) : isAuthenticated ? (
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs ${
                  isAdmin
                    ? 'border-amber-500/30 bg-amber-500/15 text-amber-300'
                    : 'border-zinc-700 bg-zinc-900 text-zinc-200'
                }`}
              >
                {isAdmin && <Shield className="h-3 w-3 text-amber-400" />}
                {user.name} ({user.role})
              </span>
              <button
                type="button"
                onClick={logout}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </div>
          ) : authMode === 'jwt' ? (
            <Link
              to="/login"
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign in
            </Link>
          ) : (
            <button
              type="button"
              onClick={loginEntra}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign in with Microsoft
            </button>
          )}
        </div>
      </div>
    </header>
  )
}

import { useState } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import Navbar from './components/Navbar'
import AdminManagePage from './pages/AdminManagePage'
import AuthPage from './pages/AuthPage'
import FeedPage from './pages/FeedPage'
import MyVideosPage from './pages/MyVideosPage'
import UploadPage from './pages/UploadPage'

export default function App() {
  const [searchQuery, setSearchQuery] = useState('')

  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="min-h-screen bg-zinc-950 text-zinc-100">
          <Navbar searchQuery={searchQuery} onSearchChange={setSearchQuery} />
          <main>
            <Routes>
              <Route
                path="/"
                element={<FeedPage searchQuery={searchQuery} onSearchChange={setSearchQuery} />}
              />
              <Route path="/upload" element={<UploadPage />} />
              <Route path="/my-videos" element={<MyVideosPage />} />
              <Route path="/manage" element={<AdminManagePage />} />
              <Route path="/login" element={<AuthPage />} />
            </Routes>
          </main>
        </div>
      </BrowserRouter>
    </AuthProvider>
  )
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, { method = 'GET', body, headers = {} } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const data = await res.json()
      message = data.detail || message
    } catch {
      // ignore non-JSON errors
    }
    const err = new Error(message)
    err.status = res.status
    throw err
  }

  return res.json()
}

export function fetchVideos(
  { q = '', mine = false, allVideos = false, creatorId = '' } = {},
  headers = {}
) {
  const params = new URLSearchParams()
  if (q.trim()) params.set('q', q.trim())
  if (mine) params.set('mine', 'true')
  if (allVideos) params.set('all_videos', 'true')
  if (creatorId) params.set('creator_id', creatorId)
  const qs = params.toString() ? `?${params.toString()}` : ''
  return request(`/api/videos${qs}`, { headers })
}

export function fetchAdminUsers(headers = {}) {
  return request('/api/videos/admin/users', { headers })
}

export function registerUser({ name, email, password }) {
  return request('/api/auth/register', {
    method: 'POST',
    body: { name, email, password },
  })
}

export function loginUser({ email, password }) {
  return request('/api/auth/login', {
    method: 'POST',
    body: { email, password },
  })
}

export function fetchCurrentUser(headers = {}) {
  return request('/api/auth/me', { headers })
}

export function fetchVideoDetail(videoId, headers = {}) {
  return request(`/api/videos/${videoId}`, { headers })
}

export function initVideoUpload(payload, headers = {}) {
  return request('/api/videos/init', {
    method: 'POST',
    body: payload,
    headers,
  })
}

export function completeVideoUpload(videoId, headers = {}) {
  return request(`/api/videos/${videoId}/complete`, {
    method: 'POST',
    headers,
  })
}

export function toggleVideoLike(videoId, headers = {}) {
  return request(`/api/videos/${videoId}/like`, {
    method: 'POST',
    headers,
  })
}

export function addVideoComment(videoId, text, headers = {}) {
  return request(`/api/videos/${videoId}/comments`, {
    method: 'POST',
    body: { text },
    headers,
  })
}

export function deleteVideoComment(videoId, commentId, headers = {}) {
  return request(`/api/videos/${videoId}/comments/${commentId}`, {
    method: 'DELETE',
    headers,
  })
}

export function deleteVideo(videoId, headers = {}) {
  return request(`/api/videos/${videoId}`, {
    method: 'DELETE',
    headers,
  })
}

/**
 * Direct-to-Blob upload using the Valet Key (SAS URL) pattern.
 * Sends x-ms-blob-type: BlockBlob so it works identically for Local Dev and Azure Blob Storage.
 */
export function uploadVideoToSasUrl(uploadUrl, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', uploadUrl, true)
    xhr.setRequestHeader('x-ms-blob-type', 'BlockBlob')
    xhr.setRequestHeader('Content-Type', file.type || 'video/mp4')

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && typeof onProgress === 'function') {
        const pct = Math.round((event.loaded / event.total) * 100)
        onProgress(pct)
      }
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        if (typeof onProgress === 'function') onProgress(100)
        resolve()
      } else {
        reject(new Error(`Direct upload failed with HTTP ${xhr.status}`))
      }
    }

    xhr.onerror = () => {
      reject(new Error('Network error during video upload.'))
    }

    xhr.send(file)
  })
}

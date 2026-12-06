import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { PublicClientApplication } from '@azure/msal-browser'
import { fetchCurrentUser, loginUser, registerUser } from '../api/client'
import { AUTH_MODE, loginRequest, msalConfig } from './msalConfig'

const AuthContext = createContext(null)

const DEV_STORAGE_KEY = 'clipstream_dev_identity'
const JWT_STORAGE_KEY = 'clipstream_jwt_token'

export const DEV_IDENTITIES = {
  guest: null,
  user: {
    id: 'dev-user-1',
    name: 'Alex Creator',
    role: 'user',
  },
  user2: {
    id: 'dev-user-2',
    name: 'Sam Viewer',
    role: 'user',
  },
  admin: {
    id: 'dev-admin-1',
    name: 'Admin Mod',
    role: 'admin',
  },
}

function loadSavedDevIdentity() {
  try {
    const raw = localStorage.getItem(DEV_STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function AuthProvider({ children }) {
  const [devUser, setDevUser] = useState(() =>
    AUTH_MODE === 'dev' ? loadSavedDevIdentity() : null
  )
  const [jwtToken, setJwtToken] = useState(() =>
    AUTH_MODE === 'jwt' ? localStorage.getItem(JWT_STORAGE_KEY) : null
  )
  const [jwtUser, setJwtUser] = useState(null)
  const [msalInstance, setMsalInstance] = useState(null)
  const [entraAccount, setEntraAccount] = useState(null)
  const [authReady, setAuthReady] = useState(AUTH_MODE === 'dev')

  // Validate saved JWT token on mount
  useEffect(() => {
    if (AUTH_MODE !== 'jwt') return
    if (!jwtToken) {
      setAuthReady(true)
      return
    }
    let active = true
    fetchCurrentUser({ Authorization: `Bearer ${jwtToken}` })
      .then((profile) => {
        if (!active) return
        setJwtUser(profile)
        setAuthReady(true)
      })
      .catch(() => {
        if (!active) return
        localStorage.removeItem(JWT_STORAGE_KEY)
        setJwtToken(null)
        setJwtUser(null)
        setAuthReady(true)
      })

    return () => {
      active = false
    }
  }, [jwtToken])

  // Initialize MSAL if AUTH_MODE=entra
  useEffect(() => {
    if (AUTH_MODE !== 'entra') return

    let active = true
    const instance = new PublicClientApplication(msalConfig)
    instance
      .initialize()
      .then(() => {
        if (!active) return
        const accounts = instance.getAllAccounts()
        if (accounts.length > 0) {
          instance.setActiveAccount(accounts[0])
          setEntraAccount(accounts[0])
        }
        setMsalInstance(instance)
        setAuthReady(true)
      })
      .catch((err) => {
        console.error('MSAL initialization failed:', err)
        if (active) setAuthReady(true)
      })

    return () => {
      active = false
    }
  }, [])

  const selectDevIdentity = useCallback((key) => {
    const chosen = DEV_IDENTITIES[key] || null
    setDevUser(chosen)
    if (chosen) {
      localStorage.setItem(DEV_STORAGE_KEY, JSON.stringify(chosen))
    } else {
      localStorage.removeItem(DEV_STORAGE_KEY)
    }
  }, [])

  const loginWithCredentials = useCallback(async (email, password) => {
    const res = await loginUser({ email, password })
    localStorage.setItem(JWT_STORAGE_KEY, res.access_token)
    setJwtToken(res.access_token)
    setJwtUser(res.user)
    return res.user
  }, [])

  const registerWithCredentials = useCallback(async (name, email, password) => {
    const res = await registerUser({ name, email, password })
    localStorage.setItem(JWT_STORAGE_KEY, res.access_token)
    setJwtToken(res.access_token)
    setJwtUser(res.user)
    return res.user
  }, [])

  const loginEntra = useCallback(async () => {
    if (!msalInstance) return
    const result = await msalInstance.loginPopup(loginRequest)
    if (result?.account) {
      msalInstance.setActiveAccount(result.account)
      setEntraAccount(result.account)
    }
  }, [msalInstance])

  const logout = useCallback(async () => {
    if (AUTH_MODE === 'dev') {
      selectDevIdentity('guest')
      return
    }
    if (AUTH_MODE === 'jwt') {
      localStorage.removeItem(JWT_STORAGE_KEY)
      setJwtToken(null)
      setJwtUser(null)
      return
    }
    if (msalInstance) {
      await msalInstance.logoutPopup()
      setEntraAccount(null)
    }
  }, [msalInstance, selectDevIdentity])

  const getAuthHeaders = useCallback(async () => {
    if (AUTH_MODE === 'dev') {
      if (!devUser) return {}
      return {
        'X-Dev-User': devUser.id,
        'X-Dev-Name': devUser.name,
        'X-Dev-Role': devUser.role,
      }
    }

    if (AUTH_MODE === 'jwt') {
      if (!jwtToken) return {}
      return { Authorization: `Bearer ${jwtToken}` }
    }

    if (!msalInstance || !entraAccount) return {}
    try {
      const tokenRes = await msalInstance.acquireTokenSilent({
        ...loginRequest,
        account: entraAccount,
      })
      return { Authorization: `Bearer ${tokenRes.accessToken}` }
    } catch {
      const tokenRes = await msalInstance.acquireTokenPopup(loginRequest)
      return { Authorization: `Bearer ${tokenRes.accessToken}` }
    }
  }, [devUser, jwtToken, entraAccount, msalInstance])

  const user = useMemo(() => {
    if (AUTH_MODE === 'dev') return devUser
    if (AUTH_MODE === 'jwt') return jwtUser
    if (!entraAccount) return null
    const claims = entraAccount.idTokenClaims || {}
    const roles = claims.roles || []
    const isAdmin = roles.some((r) => String(r).toLowerCase() === 'admin')
    return {
      id: claims.oid || entraAccount.localAccountId,
      name: entraAccount.name || entraAccount.username || 'ClipStream User',
      role: isAdmin ? 'admin' : 'user',
    }
  }, [devUser, jwtUser, entraAccount])

  const value = useMemo(
    () => ({
      authMode: AUTH_MODE,
      authReady,
      user,
      isAuthenticated: Boolean(user),
      isAdmin: user?.role === 'admin',
      selectDevIdentity,
      loginWithCredentials,
      registerWithCredentials,
      loginEntra,
      logout,
      getAuthHeaders,
    }),
    [
      authReady,
      user,
      selectDevIdentity,
      loginWithCredentials,
      registerWithCredentials,
      loginEntra,
      logout,
      getAuthHeaders,
    ]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

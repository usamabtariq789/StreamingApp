import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { PublicClientApplication } from '@azure/msal-browser'
import { AUTH_MODE, loginRequest, msalConfig } from './msalConfig'

const AuthContext = createContext(null)

const DEV_STORAGE_KEY = 'clipstream_dev_identity'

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
  const [msalInstance, setMsalInstance] = useState(null)
  const [entraAccount, setEntraAccount] = useState(null)
  const [authReady, setAuthReady] = useState(AUTH_MODE === 'dev')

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
  }, [devUser, entraAccount, msalInstance])

  const user = useMemo(() => {
    if (AUTH_MODE === 'dev') return devUser
    if (!entraAccount) return null
    const claims = entraAccount.idTokenClaims || {}
    const roles = claims.roles || []
    const isAdmin = roles.some((r) => String(r).toLowerCase() === 'admin')
    return {
      id: claims.oid || entraAccount.localAccountId,
      name: entraAccount.name || entraAccount.username || 'ClipStream User',
      role: isAdmin ? 'admin' : 'user',
    }
  }, [devUser, entraAccount])

  const value = useMemo(
    () => ({
      authMode: AUTH_MODE,
      authReady,
      user,
      isAuthenticated: Boolean(user),
      isAdmin: user?.role === 'admin',
      selectDevIdentity,
      loginEntra,
      logout,
      getAuthHeaders,
    }),
    [authReady, user, selectDevIdentity, loginEntra, logout, getAuthHeaders]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

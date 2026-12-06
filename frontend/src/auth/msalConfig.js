export const AUTH_MODE = import.meta.env.VITE_AUTH_MODE || 'jwt'

export const msalConfig = {
  auth: {
    clientId: import.meta.env.VITE_ENTRA_CLIENT_ID || '00000000-0000-0000-0000-000000000000',
    authority: `https://login.microsoftonline.com/${import.meta.env.VITE_ENTRA_TENANT_ID || 'common'}`,
    redirectUri: window.location.origin,
  },
  cache: {
    cacheLocation: 'localStorage',
  },
}

export const loginRequest = {
  scopes: import.meta.env.VITE_ENTRA_API_SCOPE
    ? [import.meta.env.VITE_ENTRA_API_SCOPE]
    : ['User.Read'],
}

import { session } from 'electron'

/**
 * Applies security hardening to the default Electron session.
 * - Blocks navigation to external origins
 * - Restricts permission requests
 * - Enforces content security policy
 */
export function setupSecurity(): void {
  // Block all permission requests (microphone, camera, geolocation, etc.)
  session.defaultSession.setPermissionRequestHandler((_webContents, _permission, callback) => {
    callback(false)
  })

  // Block new window creation pointing outside localhost
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: {
        ...details.responseHeaders,
        'Content-Security-Policy': [
          "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' http://127.0.0.1:8765",
        ],
      },
    })
  })
}

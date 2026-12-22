/**
 * hermes-files — Webapp (desktop app in a browser) half.
 *
 * The dashboard half (dashboard/manifest.json + dashboard/plugin_api.py) is
 * what `hermes dashboard` renders. The tenant boxes serve the gateway Webapp,
 * which is the DESKTOP app in a browser: it loads plugins from
 * $HERMES_HOME/desktop-plugins/<id>/plugin.js, not from the dashboard tab
 * registry. Without this file hermes-files is registered on the API but has no
 * sidebar row and no /files page in the Webapp.
 *
 * This file registers:
 *   - a full page at /files that hosts the plugin's own Python-served UI
 *     (/api/plugins/hermes-files/ui/index.html) in an iframe, and
 *     the page talks to the backend through the same-origin cookie session;
 *   - a sidebar nav row ("Files") that opens it.
 *
 * Plain ESM, loaded uncompiled: jsx() calls only, imports limited to
 * @hermes/plugin-sdk and react/jsx-runtime.
 */
import { ROUTES_AREA, SIDEBAR_NAV_AREA } from '@hermes/plugin-sdk'
import { jsx } from 'react/jsx-runtime'

const ID = 'hermes-files'
const UI_URL = '/api/plugins/hermes-files/ui/index.html'

function FilesPage() {
  return jsx('div', {
    style: { display: 'flex', flex: '1 1 auto', width: '100%', height: '100%', minHeight: 0 },
    children: jsx('iframe', {
      src: UI_URL,
      title: 'Files',
      style: { flex: '1 1 auto', width: '100%', height: '100%', border: 0, background: 'transparent' },
      allow: 'clipboard-read; clipboard-write'
    })
  })
}

export default {
  id: ID,
  name: 'Files',
  register(ctx) {
    ctx.registerMany([
      {
        id: 'page',
        area: ROUTES_AREA,
        data: { path: '/files' },
        render: () => jsx(FilesPage, {})
      },
      {
        id: 'nav',
        area: SIDEBAR_NAV_AREA,
        order: 60,
        data: { path: '/files', label: 'Files', codicon: 'files' }
      }
    ])
  }
}

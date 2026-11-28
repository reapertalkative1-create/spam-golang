// Cloudflare Pages advanced mode: the browser always uses its own origin.
// Configure API_ORIGIN in Pages settings; never put worker tokens in this file.
export default {
  async fetch(request, env) {
    const incoming = new URL(request.url);
    const isAPI = incoming.pathname === '/api' || incoming.pathname.startsWith('/api/');
    const isHealth = incoming.pathname === '/health' || incoming.pathname.startsWith('/health/');
    if (!isAPI && !isHealth) return env.ASSETS.fetch(request);
    const fail = (status, code, message) => Response.json({error: {code, message}}, {
      status, headers: {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'},
    });
    let upstream;
    try {
      upstream = new URL(env.API_ORIGIN);
      const local = env.ALLOW_HTTP_LOOPBACK === 'true' && upstream.protocol === 'http:' &&
        ['localhost', '127.0.0.1', '[::1]'].includes(upstream.hostname);
      if ((!local && upstream.protocol !== 'https:') || upstream.username || upstream.password ||
          upstream.pathname !== '/' || upstream.search || upstream.hash || upstream.origin === incoming.origin) {
        throw new Error('invalid origin');
      }
    } catch {
      return fail(503, 'api_not_configured', 'Chưa cấu hình API_ORIGIN hợp lệ trong Cloudflare Pages.');
    }
    const origin = request.headers.get('Origin');
    const websocket = request.headers.get('Upgrade')?.toLowerCase() === 'websocket';
    if (origin && origin !== incoming.origin &&
        (websocket || !['GET', 'HEAD', 'OPTIONS'].includes(request.method))) {
      return fail(403, 'origin_rejected', 'Nguồn yêu cầu không hợp lệ.');
    }
    const apiOrigin = upstream.origin;
    upstream.pathname = incoming.pathname;
    upstream.search = incoming.search;
    const forwarded = new Request(upstream.toString(), request);
    for (const key of ['Host', 'X-Real-IP', 'X-Forwarded-For', 'X-Forwarded-Host', 'X-Forwarded-Proto']) {
      forwarded.headers.delete(key);
    }
    // Redirects must be inspected before following; cookies/tokens stay on our API.
    let response;
    try {
      response = await fetch(forwarded, {redirect: 'manual'});
    } catch {
      return fail(502, 'api_unreachable', 'Không kết nối được API trên VPS. Kiểm tra tên miền, HTTPS và dịch vụ API.');
    }
    // Preserve the WebSocket object and the 101 upgrade without buffering it.
    if (response.status === 101) return response;
    const headers = new Headers(response.headers);
    headers.set('Cache-Control', 'no-store');
    headers.delete('Access-Control-Allow-Origin');
    headers.delete('Access-Control-Allow-Credentials');
    const location = headers.get('Location');
    if (location) {
      const redirect = new URL(location, upstream);
      if (redirect.origin !== apiOrigin) {
        return fail(502, 'unexpected_redirect', 'API trả về chuyển hướng ngoài máy chủ đã cấu hình.');
      }
      redirect.protocol = incoming.protocol;
      redirect.host = incoming.host;
      headers.set('Location', redirect.toString());
    }
    // Stream uploads/downloads and keep HttpOnly Set-Cookie on the dashboard host.
    return new Response(response.body, {status: response.status, statusText: response.statusText, headers});
  },
};

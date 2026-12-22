// Optional module Worker adapter. The original handler retains its existing routes.
// Use a dedicated D1 table and set NOMO_CLEANUP_SECRET to the NOMO registry secret.
const select = 'SELECT revision, entries FROM nomo_cleanup WHERE id = 1';
const update = 'UPDATE nomo_cleanup SET revision = revision + 1, entries = ? WHERE id = 1 AND revision = ?';

export function withAccountCleanup(original) {
  return {
    ...original,
    async fetch(request, env, ctx) {
      const path = new URL(request.url).pathname;
      const write = path === '/accounts/cleanup';
      if (!write && !(path === '/accounts' && request.method === 'GET'))
        return original.fetch(request, env, ctx);
      const failure = (status, error) => Response.json({ok:false, error}, {status});
      if (write) {
        if (request.method !== 'POST') return failure(405, 'POST required');
        if (!env.NOMO_CLEANUP_SECRET || request.headers.get('X-Nomo-Secret') !== env.NOMO_CLEANUP_SECRET)
          return failure(403, 'Unauthorized');
        const data = await request.json().catch(() => null);
        const entries = data?.entries;
        if (!Number.isSafeInteger(data?.revision) || !entries || typeof entries !== 'object' ||
            Array.isArray(entries) || Object.keys(entries).length > 5000 ||
            Object.entries(entries).some(([uid, t]) => !/^[1-9]\d{0,19}$/.test(uid) ||
              !Number.isSafeInteger(t) || t < 0 || t >= 1e10))
          return failure(400, 'Invalid archive');
        const result = await env.CLEANUP_DB.prepare(update).bind(JSON.stringify(entries), data.revision).run();
        if (result.meta.changes !== 1) return failure(409, 'Refresh before applying changes');
        return Response.json({ok:true, revision:data.revision+1});
      }
      const response = await original.fetch(request, env, ctx);
      if (!response.ok) return response;
      const data = await response.json();
      if (!Array.isArray(data.accounts)) return failure(502, 'Expected an account list');
      const snapshot = await env.CLEANUP_DB.prepare(select).first();
      if (!snapshot) return failure(503, 'Initialize account archive');
      data.cleanup = {revision:snapshot.revision, entries:JSON.parse(snapshot.entries)};
      const headers = new Headers(response.headers);
      for (const key of ['content-length','content-encoding','etag']) headers.delete(key);
      headers.set('Cache-Control','no-store');
      return Response.json(data, {headers});
    }
  };
}

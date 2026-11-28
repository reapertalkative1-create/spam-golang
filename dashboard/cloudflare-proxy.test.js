// @vitest-environment node
import {afterEach, describe, expect, it, vi} from 'vitest';
import proxy from './public/_worker.js';
const env = {API_ORIGIN:'https://api.example.com', ASSETS:{fetch:vi.fn()}};
afterEach(()=>vi.unstubAllGlobals());
describe('Cloudflare dashboard proxy',()=>{
 it('streams login and cookies through the same dashboard origin',async()=>{
  const upstream=vi.fn(async req=>{
   expect(req.url).toBe('https://api.example.com/api/auth/login');
   expect(req.headers.get('Origin')).toBe('https://dashboard.pages.dev');
   expect(req.headers.get('Cookie')).toBe('tfcc_session=old');
   expect(req.headers.get('X-Real-IP')).toBeNull();
   expect(await req.json()).toEqual({username:'operator',password:'synthetic-test-value'});
   return Response.json({csrf_token:'test-csrf'}, {headers:{'Set-Cookie':'tfcc_session=new; Path=/; HttpOnly; Secure; SameSite=Lax'}});
  });
  vi.stubGlobal('fetch',upstream);
  const result=await proxy.fetch(new Request('https://dashboard.pages.dev/api/auth/login',{
   method:'POST',headers:{Origin:'https://dashboard.pages.dev',Cookie:'tfcc_session=old','X-Real-IP':'forged'},
   body:JSON.stringify({username:'operator',password:'synthetic-test-value'})}),env);
  expect(result.headers.get('Set-Cookie')).toContain('HttpOnly; Secure');
  expect(result.headers.get('Cache-Control')).toBe('no-store');
  expect(await result.json()).toEqual({csrf_token:'test-csrf'});
  expect(upstream.mock.calls[0][1]).toEqual({redirect:'manual'});
 });
 it('passes CSRF, multipart uploads, query strings and worker authentication',async()=>{
  vi.stubGlobal('fetch',vi.fn(async req=>{
   expect(req.url).toBe('https://api.example.com/api/test?limit=2');
   expect(req.headers.get('X-CSRF-Token')).toBe('token');
   expect(req.headers.get('Authorization')).toBe('Bearer synthetic-worker');
   expect((await req.formData()).get('name')).toBe('value');
   return new Response(null,{status:204});
  }));
  const body=new FormData();body.set('name','value');
  expect((await proxy.fetch(new Request('https://dashboard.pages.dev/api/test?limit=2',{
   method:'POST',body,headers:{'X-CSRF-Token':'token',Authorization:'Bearer synthetic-worker'}}),env)).status).toBe(204);
 });
 it('passes websocket upgrades without rebuilding the response',async()=>{
  const upgrade={status:101,webSocket:{}};
  vi.stubGlobal('fetch',vi.fn(async req=>{expect(req.headers.get('Upgrade')).toBe('websocket');return upgrade;}));
  expect(await proxy.fetch(new Request('https://dashboard.pages.dev/api/ws/events',{headers:{Upgrade:'websocket',Origin:'https://dashboard.pages.dev'}}),env)).toBe(upgrade);
 });
 it('rejects foreign browser mutations before touching the API',async()=>{
  const fetcher=vi.fn();vi.stubGlobal('fetch',fetcher);
  const response=await proxy.fetch(new Request('https://dashboard.pages.dev/api/auth/login',{
   method:'POST',headers:{Origin:'https://foreign.example'}}),env);
  expect(response.status).toBe(403);expect(fetcher).not.toHaveBeenCalled();
 });
 it.each(['','http://remote.example','https://user:pass@api.example','https://api.example/path','https://dashboard.pages.dev'])('rejects invalid upstream %s',async API_ORIGIN=>{
  expect((await proxy.fetch(new Request('https://dashboard.pages.dev/api/auth/me'),{...env,API_ORIGIN})).status).toBe(503);
 });
 it('rewrites internal redirects and refuses external ones',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(null,{status:307,headers:{Location:'https://api.example.com/api/routes/'}})));
  expect((await proxy.fetch(new Request('https://dashboard.pages.dev/api/routes'),env)).headers.get('Location')).toBe('https://dashboard.pages.dev/api/routes/');
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(null,{status:302,headers:{Location:'https://other.example/'}})));
  expect((await proxy.fetch(new Request('https://dashboard.pages.dev/api/routes'),env)).status).toBe(502);
 });
 it('does not turn the asset server into an API catch-all',async()=>{
  const asset=new Response('app');const ASSETS={fetch:vi.fn(async()=>asset)};
  expect(await proxy.fetch(new Request('https://dashboard.pages.dev/accounts'),{...env,ASSETS})).toBe(asset);
 });
});

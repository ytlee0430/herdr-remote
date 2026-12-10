import { test } from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { WebSocket } from 'ws';
import { chromium } from 'playwright-core';

const delay = ms => new Promise(r => setTimeout(r, ms));
async function until(check, timeout = 15000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) { if (await check()) return; await delay(50); }
  throw Error('Timed out waiting for condition');
}
async function relay(t) {
  const dir = mkdtempSync(join(tmpdir(), 'core-relay-'));
  const credentials = join(dir, 'credentials.json');
  writeFileSync(credentials, JSON.stringify({ browserPassword: 'test-browser', clientToken: 'test-client' }), { mode: 0o600 });
  const server = spawn(process.execPath, ['relay.mjs'], { env: { ...process.env, HOST: '127.0.0.1', PORT: '0', CREDENTIALS_FILE: credentials } });
  let logs = '';
  server.stdout.on('data', b => logs += b); server.stderr.on('data', b => logs += b);
  t.after(async () => { server.kill(); await Promise.race([once(server, 'exit'), delay(1000)]); rmSync(dir, { recursive: true, force: true }); });
  await until(() => /listening on (\d+)/.test(logs));
  const base = `http://127.0.0.1:${/listening on (\d+)/.exec(logs)[1]}`;
  const login = await fetch(base + '/api/login', { method: 'POST', headers: { Origin: base }, body: JSON.stringify({ password: 'test-browser' }) });
  const cookie = login.headers.get('set-cookie').split(';')[0];
  return { dir, base, browserHeaders: { Cookie: cookie, Origin: base }, clientHeaders: { Authorization: 'Bearer test-client', 'Content-Type': 'application/json' } };
}

test('same-process reconnect invalidates old generation and drops queued input', async t => {
  const { base, clientHeaders, browserHeaders } = await relay(t);
  const register = instance => fetch(base + '/api/client/register', { method: 'POST', headers: clientHeaders,
    body: JSON.stringify({ id: 'vdi', instance, backend: 'herdr-core', terminal: false, capabilities: ['mobile-v1', 'mobile-v2', 'mobile-v3'] }) });
  const first = await (await register('a'.repeat(48))).json();
  assert.equal((await register('b'.repeat(48))).status, 409);
  const ws = new WebSocket(base.replace('http:', 'ws:') + '/terminal?id=vdi&mode=mobile', { headers: browserHeaders });
  ws.on('error', () => {}); t.after(() => ws.terminate()); await once(ws, 'open');
  ws.send(JSON.stringify({ type: 'mobile', operation: 'prompt', requestId: 'old', params: { paneId: 'hc_old', text: 'must not replay' } }));
  await delay(50);
  const closed = once(ws, 'close');
  const second = await (await register('a'.repeat(48))).json();
  assert.notEqual(first.generation, second.generation);
  assert.equal((await closed)[0], 1012);
  const oldHeaders = { ...clientHeaders, 'X-Client-Generation': first.generation };
  assert.equal((await fetch(base + '/api/client/poll?id=vdi&ack=0', { headers: oldHeaders })).status, 409);
  assert.equal((await fetch(base + '/api/client/output?id=vdi', { method: 'POST', headers: oldHeaders, body: JSON.stringify({ seq: 1 }) })).status, 409);
  const next = new WebSocket(base.replace('http:', 'ws:') + '/terminal?id=vdi&mode=mobile', { headers: browserHeaders });
  next.on('error', () => {}); t.after(() => next.terminate()); await once(next, 'open');
  const commands = await (await fetch(base + '/api/client/poll?id=vdi&ack=0', { headers: { ...clientHeaders, 'X-Client-Generation': second.generation } })).json();
  assert.deepEqual(commands.commands.map(c => c.type), ['mobile_attach']);
  const summary = await (await fetch(base + '/api/clients', { headers: browserHeaders })).json();
  assert.equal(summary.clients[0].backend, 'herdr-core');
  assert.equal(summary.clients[0].terminal, false);
  assert.equal(JSON.stringify(summary).includes('a'.repeat(48)), false);
});

test('outbound Python bridge reconnects after lost acknowledgements without replay', { timeout: 40000 }, async t => {
  const { base, dir, browserHeaders } = await relay(t);
  const statePath = join(dir, 'hc-state.json'), token = join(dir, 'token'), executable = join(dir, 'hc');
  writeFileSync(token, 'test-client', { mode: 0o600 });
  writeFileSync(statePath, JSON.stringify({ core: 'fixture-core', terminals: { t1: {
    address: 't1', pid: 100, created_ms: 1234, state: 'live', cwd: '/tmp', name: 'original'
  } } }));
  writeFileSync(executable, `#!/bin/sh\nexec python3 '${resolve('test/core_fixture.py').replaceAll("'", "'\\''")}' "$@"\n`, { mode: 0o700 });
  let dropped = 0, registrations = 0, client, socket;
  const proxy = http.createServer((req, res) => {
    const chunks = [];
    req.on('data', b => chunks.push(b));
    req.on('end', () => {
      const body = Buffer.concat(chunks), message = body.length ? JSON.parse(body) : {};
      if (req.url === '/api/client/register') registrations++;
      const drop = req.url.startsWith('/api/client/output') && message.operation === 'prompt' && message.result?.submitted && dropped < 3;
      const upstream = http.request(base + req.url, { method: req.method, headers: req.headers }, response => {
        if (drop) { dropped++; response.resume(); response.on('end', () => res.destroy()); }
        else { res.writeHead(response.statusCode, response.headers); response.pipe(res); }
      });
      upstream.on('error', () => res.destroy()); upstream.end(body);
    });
    req.on('error', () => res.destroy());
  });
  await new Promise(r => proxy.listen(0, '127.0.0.1', r));
  t.after(async () => {
    socket?.terminate();
    if (client?.exitCode === null) { client.kill('SIGINT'); await Promise.race([once(client, 'exit'), delay(2000)]); if (client.exitCode === null) client.kill('SIGKILL'); }
    proxy.closeAllConnections(); proxy.close();
  });
  client = spawn('python3', ['client.py', '--backend', 'herdr-core', '--hc', executable, '--server', `http://127.0.0.1:${proxy.address().port}`, '--id', 'core-test', '--token-file', token],
    { env: { ...process.env, HC_FIXTURE_STATE: statePath, NO_PROXY: '127.0.0.1', no_proxy: '127.0.0.1' } });
  let logs = ''; client.stdout.on('data', b => logs += b); client.stderr.on('data', b => logs += b);
  await until(() => logs.includes('Connected'));
  let messages = [], seq = 0;
  async function connect() {
    messages = [];
    socket = new WebSocket(base.replace('http:', 'ws:') + '/terminal?id=core-test&mode=mobile', { headers: browserHeaders });
    socket.on('error', () => {}); socket.on('message', b => messages.push(JSON.parse(b)));
    await once(socket, 'open');
  }
  async function rpc(operation, params = {}) {
    const requestId = String(++seq);
    socket.send(JSON.stringify({ type: 'mobile', operation, requestId, params }));
    await until(() => messages.some(m => m.requestId === requestId));
    const reply = messages.find(m => m.requestId === requestId);
    assert.equal(reply.error, undefined);
    return reply.result;
  }
  await connect();
  const original = (await rpc('panes')).panes[0];
  const closed = once(socket, 'close');
  await rpc('prompt', { paneId: original.id, text: 'only once' });
  await closed;
  await until(() => registrations >= 2);
  await connect();
  assert.equal((await rpc('panes')).panes[0].id, original.id);
  assert.match((await rpc('read', { paneId: original.id })).text, /only once/);
  await rpc('key', { paneId: original.id, key: 'esc' });
  const created = await rpc('create', { paneId: original.id, label: 'new shell' });
  await rpc('close', { paneId: created.paneId, terminalId: created.paneId, confirmed: true });
  const state = JSON.parse(readFileSync(statePath, 'utf8'));
  assert.equal(dropped, 3);
  assert.deepEqual(state.sends, ['only once']);
  assert.deepEqual(state.keys, ['esc']);
  assert.equal(state.terminals.t1.state, 'live');
  assert.equal(state.terminals.t2.state, 'finished');
});

test('browser hc controls and reconnect preserve drafts without replay', { timeout: 60000 }, async t => {
  const { base, dir } = await relay(t);
  const statePath = join(dir, 'hc-state.json'), token = join(dir, 'token'), executable = join(dir, 'hc');
  writeFileSync(token, 'test-client', { mode: 0o600 });
  writeFileSync(statePath, JSON.stringify({ core: 'fixture-core', terminals: { t1: {
    address: 't1', pid: 100, created_ms: 1234, state: 'live', cwd: '/tmp', name: 'original', status: { app: 'codex', state: 'idle' }
  } } }));
  writeFileSync(executable, `#!/bin/sh\nexec python3 '${resolve('test/core_fixture.py').replaceAll("'", "'\\''")}' "$@"\n`, { mode: 0o700 });
  const state = () => JSON.parse(readFileSync(statePath, 'utf8'));
  let dropped = 0, registrations = 0, client, browser;
  // Fault only the bridge's outbound HTTP connection. Relay accepted the output,
  // but the bridge loses all three replies. It must re-register, not resend input.
  const proxy = http.createServer(async (req, res) => {
    const chunks = []; for await (const chunk of req) chunks.push(chunk);
    const body = Buffer.concat(chunks);
    if (req.url === '/api/client/register') registrations++;
    const message = body.length ? JSON.parse(body) : {};
    const drop = req.url.startsWith('/api/client/output') && message.operation === 'prompt' && message.result?.submitted && dropped < 3;
    const upstream = http.request(base + req.url, { method: req.method, headers: req.headers }, response => {
      if (drop) { dropped++; response.resume(); response.on('end', () => res.destroy()); }
      else { res.writeHead(response.statusCode, response.headers); response.pipe(res); }
    });
    upstream.on('error', () => res.destroy()); upstream.end(body);
  });
  await new Promise(r => proxy.listen(0, '127.0.0.1', r));
  t.after(async () => {
    await browser?.close();
    if (client?.exitCode === null) { client.kill('SIGINT'); await Promise.race([once(client, 'exit'), delay(2000)]); if (client.exitCode === null) client.kill('SIGKILL'); }
    proxy.closeAllConnections(); proxy.close();
  });
  client = spawn('python3', ['client.py', '--backend', 'herdr-core', '--hc', executable, '--server', `http://127.0.0.1:${proxy.address().port}`, '--id', 'core-test', '--token-file', token],
    { env: { ...process.env, HC_FIXTURE_STATE: statePath, NO_PROXY: '127.0.0.1', no_proxy: '127.0.0.1' } });
  let logs = ''; client.stdout.on('data', b => logs += b); client.stderr.on('data', b => logs += b);
  await until(() => logs.includes('Connected'));
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  let connections = 0; page.on('websocket', () => connections++);
  await page.goto(base);
  await page.locator('#password').fill('test-browser'); await page.locator('#loginForm button').click();
  await page.locator('#connect').click();
  await until(async () => !(await page.locator('#sendPrompt').isDisabled()));
  assert.equal(await page.locator('#textLayout').inputValue(), 'conversation');
  assert.equal(await page.locator('#textLayout option[value=conversation]').isDisabled(), false);
  await page.locator('#textLayout').selectOption('lines');
  assert.equal(await page.locator('#terminalMode').isDisabled(), true);
  assert.equal(await page.locator('#modelButton').isDisabled(), true);
  assert.equal(await page.locator('#migrateContext').isDisabled(), false);
  await page.locator('#prompt').fill('only once'); await page.locator('#sendPrompt').click();
  await until(() => state().sends?.length === 1);
  await until(async () => await page.locator('#prompt').inputValue() === '');
  await page.locator('#prompt').fill('unsent draft');
  await until(() => registrations >= 2 && connections >= 2, 25000);
  await until(async () => !(await page.locator('#sendPrompt').isDisabled()));
  assert.deepEqual(state().sends, ['only once']);
  assert.equal(await page.locator('#prompt').inputValue(), 'unsent draft');
  assert.equal(await page.locator('#paneTitle').textContent(), 'original');
  await page.locator('[data-key="escape"]').click();
  await until(() => state().keys?.includes('esc'));
  await page.locator('#newWindow').click();
  await page.locator('#windowName').fill('new shell'); await page.locator('#submitCreate').click();
  await until(async () => await page.locator('#paneTitle').textContent() === 'new shell');
  await page.locator('#closePane').click(); await page.locator('#confirmClosePane').click();
  await until(() => state().terminals.t2?.state === 'finished');
  assert.equal(state().terminals.t1.state, 'live');
  assert.deepEqual(errors, []);
  await page.locator('#devicePanel summary').click(); await page.locator('#disconnect').click();
  const stoppedAt = connections; await delay(5500);
  assert.equal(connections, stoppedAt, 'manual disconnect must not reconnect');
});

test('core-v5 context controls route with explicit target and action validation', async t => {
  const {base,clientHeaders,browserHeaders}=await relay(t);
  const response=await fetch(base+'/api/client/register',{method:'POST',headers:clientHeaders,body:JSON.stringify({id:'context-test',backend:'herdr-core',terminal:false,capabilities:['mobile-v1','mobile-v4','mobile-v5']})});
  const {generation}=await response.json();
  const socket=new WebSocket(base.replace('http:','ws:')+'/terminal?id=context-test&mode=mobile',{headers:browserHeaders});
  socket.on('error',()=>{});t.after(()=>socket.terminate());await once(socket,'open');
  socket.send(JSON.stringify({type:'mobile',operation:'contextControl',requestId:'prepare',params:{paneId:'hc_test',action:'prepare',confirmed:true}}));
  await delay(100);
  const result=await (await fetch(base+'/api/client/poll?id=context-test&ack=0',{headers:{...clientHeaders,'X-Client-Generation':generation}})).json();
  const command=result.commands.find(c=>c.operation==='contextControl');
  assert.equal(command.params.action,'prepare');assert.equal(command.params.paneId,'hc_test');
  const error=once(socket,'message');
  socket.send(JSON.stringify({type:'mobile',operation:'contextControl',requestId:'invalid',params:{paneId:'hc_test',action:'arbitrary'}}));
  assert.match(String((await error)[0]),/Invalid core context control/);
});

const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

test('the worker caches public assets and removes old member-pass storage', async () => {
  const origin = 'https://orionex.test';
  const events = {};
  const storage = new Map([['orionex-v2-pass', new Map()], ['orionex-v3-static', new Map()], ['other-app', new Map()]]);
  let offline = false;
  const cache = (name) => {
    if (!storage.has(name)) storage.set(name, new Map());
    return storage.get(name);
  };
  const scope = {
    Response, URL,
    Request: class { constructor(path) { this.url = new URL(path, origin).href; } },
    self: { location: { origin }, clients: { claim: async () => {} }, skipWaiting: async () => {},
      addEventListener: (name, handler) => { events[name] = handler; } },
    caches: {
      keys: async () => [...storage.keys()], delete: async (name) => storage.delete(name),
      open: async (name) => ({ add: async (request) => cache(name).set(request.url, new Response('offline screen')),
        match: async (request) => cache(name).get(request.url), put: async (request, body) => cache(name).set(request.url, body) }),
      match: async (path) => cache('orionex-v4-static').get(new URL(path, origin).href),
    },
    fetch: async (request) => {
      if (offline) throw new Error('Offline');
      return new Response('network', { headers: { 'Cache-Control': request.url.includes('private') ? 'private, no-store' : 'public' } });
    },
  };
  vm.runInNewContext(fs.readFileSync('core/static/core/sw.js', 'utf8'), scope);
  function fire(name, data = {}) {
    let work;
    events[name]({ ...data, waitUntil: (value) => { work = value; }, respondWith: (value) => { work = value; } });
    return work;
  }
  await fire('install');
  await fire('activate');
  assert.deepEqual([...storage.keys()], ['other-app', 'orionex-v4-static']);
  const fetch = (path, mode = 'same-origin') => fire('fetch', { request: { url: origin + path, method: 'GET', mode } });
  await fetch('/static/app.abcdef123456.js');
  assert.equal(fetch('/static/unversioned.js'), undefined);
  await fetch('/static/private.abcdef123456.js');
  assert.equal(fetch('/workspace/sync/?topic=summary'), undefined);
  assert.equal(fetch('/qr/1234/'), undefined);
  await fetch('/profile/', 'navigate');
  assert.deepEqual([...cache('orionex-v4-static').keys()], [origin + '/offline/', origin + '/static/app.abcdef123456.js']);
  offline = true;
  assert.equal(await (await fetch('/profile/', 'navigate')).text(), 'offline screen');
  assert.equal(await (await fetch('/static/app.abcdef123456.js')).text(), 'network');
});

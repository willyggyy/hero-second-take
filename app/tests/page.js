// Runs the page's own program without a browser:  node page.js < {"run": ["parse([...])", ...], "files": {"name": "path"}, "site": "http://...", "search": "?phone", "kept": {what the browser has stored}}
// Everything it touches on screen is a stand-in that swallows whatever is done to it.  With a site it can also talk to the camera there.
const fs = require('fs'), path = require('path'), vm = require('vm');
const any = () => new Proxy(function () { }, {
  get: (t, k) => k === Symbol.toPrimitive ? () => '' : k === Symbol.iterator ? function* () { } : k === 'then' ? undefined : any(),
  apply: any, construct: any, set: () => true,
});
const page = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const code = page.slice(page.lastIndexOf('<script>') + 8, page.lastIndexOf('</script>'));
const ask = JSON.parse(fs.readFileSync(0, 'utf8'));
const world = {
  document: any(), IntersectionObserver: any(), MediaSource: undefined, matchMedia: () => ({ matches: false, addEventListener() { } }), navigator: {},
  location: { protocol: 'http:', search: ask.search || '', hostname: '10.5.5.9', port: '8080' }, localStorage: { getItem: k => (ask.kept || {})[k] ?? null, setItem() { } },
  fetch: () => new Promise(() => { }), addEventListener() { }, setTimeout: () => 0, clearTimeout() { }, setInterval: () => 0, clearInterval() { }, requestAnimationFrame: () => 0,
  URL, URLSearchParams, btoa, TextEncoder, TextDecoder, AbortController, console, Buffer, performance,
};
world.window = world.self = world;
vm.createContext(world);
vm.runInContext(code, world);
for (const [k, v] of Object.entries(ask.files || {})) world[k] = new Uint8Array(fs.readFileSync(v));
/* the camera's port 8554, where the live picture comes from, is another one here */
const to = u => { u = new URL(u, ask.site); return u.port === '8554' ? new URL(u.pathname, ask.push) : u; };
if (ask.site) Object.assign(world, { fetch: (u, how) => fetch(to(u), how), setTimeout, clearTimeout, setInterval, clearInterval });
(async () => {
  const out = [];
  for (const x of ask.run) out.push(await vm.runInContext(x, world));
  fs.writeSync(1, JSON.stringify(out));
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });

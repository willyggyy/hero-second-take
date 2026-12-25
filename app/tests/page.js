// Runs the page's own program without a browser:  node page.js < {"calls": [["parse", [...]], ...]}
// Everything it touches on screen is a stand-in that swallows whatever is done to it.
const fs = require('fs'), path = require('path'), vm = require('vm');
const any = () => new Proxy(function () { }, {
  get: (t, k) => k === Symbol.toPrimitive ? () => '' : k === Symbol.iterator ? function* () { } : k === 'then' ? undefined : any(),
  apply: any, construct: any, set: () => true,
});
const page = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const code = page.slice(page.lastIndexOf('<script>') + 8, page.lastIndexOf('</script>'));
const world = {
  document: any(), IntersectionObserver: any(), MediaSource: undefined, matchMedia: () => ({ matches: false, addEventListener() { } }), navigator: {},
  location: { protocol: 'http:', search: '', hostname: '10.5.5.9', port: '8080' }, localStorage: { getItem: () => null, setItem() { } },
  fetch: () => new Promise(() => { }), addEventListener() { }, setTimeout: () => 0, clearTimeout() { }, setInterval: () => 0, requestAnimationFrame: () => 0,
  URL, URLSearchParams, TextEncoder, TextDecoder, AbortController, console, Buffer, performance,
};
world.window = world.self = world;
vm.createContext(world);
vm.runInContext(code, world);
const ask = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const [k, v] of Object.entries(ask.files || {})) world[k] = new Uint8Array(fs.readFileSync(v));
fs.writeSync(1, JSON.stringify(ask.run.map(x => vm.runInContext(x, world)) ));
process.exit(0);

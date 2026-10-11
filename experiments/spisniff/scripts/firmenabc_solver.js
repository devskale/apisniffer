#!/usr/bin/env node
// Löst die FirmenABC-JS-Challenge: liest 429-HTML von stdin, druckt Cookie-Zeile nach stdout
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(0, 'utf8');
const m = html.match(/<script[^>]*>([\s\S]*?)<\/script>/);
if (!m) { console.error('kein script gefunden'); process.exit(2); }
const js = m[1];
const sandbox = {
  document: {cookie: ''},
  location: {href: 'https://www.firmenabc.at/'},
  setTimeout: (fn, ms) => { if (typeof fn === 'function') fn(); },
  setInterval: () => {},
  navigator: {userAgent: 'Mozilla/5.0'},
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  String, Math, Array, Object, RegExp, parseInt, parseFloat, Date, unescape, escape, decodeURIComponent, encodeURIComponent, Error, JSON, Number, Boolean,
};
sandbox.window = sandbox;
try {
  vm.runInContext(js, vm.createContext(sandbox), {timeout: 5000});
} catch (e) { /* cookie evtl. schon gesetzt */ }
const cookie = sandbox.document.cookie;
if (!cookie) { console.error('kein cookie gesetzt'); process.exit(1); }
console.log(cookie);

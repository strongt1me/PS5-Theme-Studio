// Free ports for the browser tools (studio_audit, ui_audit, navtest, docs_shots): each run takes its own, so
// several can run side by side (one language each) and none meets a program that uses a fixed port.
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
import { createServer } from 'node:net';

/** { name: port } for every name, all different and free on 127.0.0.1 right now. */
export async function freePorts(...names) {
  const held = await Promise.all(names.map(() => new Promise((res, rej) => {
    const s = createServer().once('error', rej).once('listening', () => res(s));
    s.listen(0, '127.0.0.1');
  })));
  const ports = Object.fromEntries(names.map((n, i) => [n, held[i].address().port]));
  await Promise.all(held.map(s => new Promise(res => { s.close(res); })));
  return ports;
}

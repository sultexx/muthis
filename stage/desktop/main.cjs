const { app } = require('electron');
const { Session, endpoint } = require('./session.cjs');
const { choose, localOnly, overlay } = require('./window.cjs');
const url = process.env.MUTHIS_STAGE_URL;
delete process.env.MUTHIS_STAGE_URL;

// Closing the comparison panel is followed by the click-through window.
app.on('window-all-closed', () => {});
async function run() {
  if (!endpoint(url)) throw new Error();
  await app.whenReady();
  localOnly();
  const preferred = process.env.MUTHIS_DROP;
  const design = ['pearl', 'nib'].includes(preferred) ? preferred
    : process.argv.includes('--demo') ? await choose() : 'pearl';
  if (design === 'exit') return app.quit();
  const display = await overlay(design, (turn, fields) => {
    if (!fields) link.scene = null;
    else if (turn === link.turn && !link.cancelled && !link.waiting) {
      link.scene = fields;
      link.send('scene.state', fields);
    }
  });
  display.win.on('closed', () => app.quit());
  const socket = new WebSocket(url);
  const link = new Session(raw => {
    if (socket.readyState === WebSocket.OPEN) socket.send(raw);
  }, display.draw);
  socket.onopen = () => link.start();
  socket.onmessage = event => link.read(event.data);
  socket.onerror = fail;
  socket.onclose = () => app.quit();
}
function fail() {
  console.error('Stage could not open the local connection.');
  app.exit(1);
}
run().catch(fail);

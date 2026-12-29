const { app } = require('electron');
const { Session, endpoint } = require('./session.cjs');
const { localOnly, overlay, studio } = require('./window.cjs');
const { quiet } = require('./quiet.cjs');
const url = process.env.MUTHIS_STAGE_URL;
delete process.env.MUTHIS_STAGE_URL;

app.on('window-all-closed', () => {});
async function run() {
  if (process.argv.includes('--studio')) {
    await app.whenReady();
    localOnly();
    const win = await studio();
    win.once('closed', () => app.quit());
    return;
  }
  if (!endpoint(url)) throw new Error();
  await app.whenReady();
  localOnly();
  const display = await overlay((turn, fields) => {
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
  }, m=>['health','setting'].includes(m.t)?windows.receive(m):display.draw(m));
  const windows=quiet({draw:display.draw,send:(t,fields)=>link.send(t,fields),demo:process.argv.includes('--demo')});
  socket.onopen = () => link.start();
  socket.onmessage = event => link.read(event.data);
  socket.onerror = fail;
  socket.onclose = () => app.quit();
  await windows.first();
}
function fail() {
  console.error('Stage could not open the local connection.');
  app.exit(1);
}
run().catch(fail);

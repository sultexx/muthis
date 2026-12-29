const { contextBridge, ipcRenderer } = require('electron');
const onMessage = callback => ipcRenderer.on('message', (_event, m) => callback(m));
const page = location.pathname;
if (page === '/desktop/choose.html') {
  contextBridge.exposeInMainWorld('pick', design => ipcRenderer.send('choose', design));
} else {
  const api = { receive: callback => { onMessage(callback); } };
  if (page === '/desktop/scene.html') api.report = (turn, fields) => ipcRenderer.send('scene-state', turn, fields);
  contextBridge.exposeInMainWorld('stage', api);
}

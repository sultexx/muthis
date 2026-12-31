const { contextBridge, ipcRenderer } = require('electron');
const onMessage = callback => ipcRenderer.on('message', (_event, m) => callback(m));
const page = location.pathname;
const api = { endurance:process.argv.includes('--endurance'), debug: process.argv.includes('--checks'), benchmark: process.argv.includes('--first'), receive: callback => { onMessage(callback); } };
if (page==='/desktop/scene.html'||page==='/desktop/studio.html') api.asset=id=>ipcRenderer.invoke('part-asset',id);
if(page==='/desktop/scene.html')api.drawing=(name,set)=>ipcRenderer.invoke('drawing',name,set);
if (page === '/desktop/scene.html') api.report = (turn, fields, serial) => ipcRenderer.send('scene-state', turn, fields, serial);
if (['/desktop/scene.html','/desktop/ink.html','/desktop/quiet.html'].includes(page))
  api.action = (type, data) => ipcRenderer.send('panel-action', type, data);
contextBridge.exposeInMainWorld('stage', api);

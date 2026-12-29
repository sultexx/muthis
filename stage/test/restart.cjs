// Exercise the actual main process. Close only this test instance after the second handshake.
const { app,ipcMain }=require('electron');
setTimeout(()=>app.exit(2),30000);
ipcMain.once('scene-state',()=>setTimeout(()=>app.quit(),400));
require('../desktop/main.cjs');

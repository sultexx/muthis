// The real stage with windows that never appear: its scenes compute and report, and nothing covers his screen.
const { BaseWindow, BrowserWindow } = require('electron');
for (const Window of [BaseWindow, BrowserWindow]) Window.prototype.show = Window.prototype.showInactive = function () {};
require('../stage/desktop/main.cjs');

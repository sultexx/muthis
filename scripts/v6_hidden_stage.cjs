// The real stage with windows that nobody can see or click: its scenes compute, draw and report, and nothing covers his screen.
// They must be open, because a window that is not shown gets no frames, and from stage-7 on a scene reports with its first frame.
const { BaseWindow, BrowserWindow } = require('electron');
for (const Window of [BaseWindow, BrowserWindow]) {
  const own = name => Object.hasOwn(Window.prototype, name) || Window === BaseWindow;
  if (!own('showInactive')) continue;
  const { showInactive, setIgnoreMouseEvents } = Window.prototype;
  Window.prototype.show = Window.prototype.showInactive = function () {
    this.setOpacity(0);
    setIgnoreMouseEvents.call(this, true);
    showInactive.call(this);
    this.setOpacity(0);
  };
  Window.prototype.setIgnoreMouseEvents = function () { setIgnoreMouseEvents.call(this, true); };
}
require('../stage/desktop/main.cjs');

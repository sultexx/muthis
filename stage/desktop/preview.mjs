// The ordinary studio embeds the same local documents as the protected desktop.
import { Clock } from './playback.mjs';
export const preview = !!window.frameElement;
export const stage = preview ? {
  receive(fn) { window.previewMessage = fn; },
  report(turn,fields) { parent.previewReport?.(turn,fields,window.frameElement); },
  action(type,data) { parent.previewAction?.(type,data,window.frameElement); }
} : window.stage;
if (preview) {
  const clock = window.previewClock = new Clock();
  window.requestAnimationFrame = clock.raf;
  window.cancelAnimationFrame = clock.cancel;
  performance.now = clock.now;
}

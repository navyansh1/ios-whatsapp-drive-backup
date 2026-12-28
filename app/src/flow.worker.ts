// Draws the moving backgrounds away from the rest of the app, so opening a chat or searching never makes them stutter.
import { createFlow, type Flow } from './flow-core';

const SPEED = 2.2;               // how fast the sky and water move on the phone
const flows = new Map<number, { flow: Flow; on: boolean }>();
const pictures = new Map<string, Promise<ImageBitmap>>();
let look: { url: string; paper: number[] } | null = null, asleep = false, still = false, timer = 0, checked = 0;
const seconds = () => (performance.timeOrigin + performance.now()) / 1000 % 20000;
const next = (work: () => void) => (self.requestAnimationFrame ? self.requestAnimationFrame(work) : self.setTimeout(work, 16)) as number;

function load(url: string) {
  let picture = pictures.get(url);
  if (!picture) {
    picture = fetch(url).then(answer => answer.blob()).then(blob => createImageBitmap(blob));
    pictures.set(url, picture);
    picture.catch(() => pictures.delete(url));
  }
  return picture;
}
async function dress() {
  const wanted = look;
  if (!wanted) return;
  const image = await load(wanted.url);
  if (look !== wanted) return;
  for (const { flow } of flows.values()) flow.picture(image, wanted.paper, seconds());
  for (const [id, { flow }] of flows) { flow.draw(seconds()); if (flow.well()) self.postMessage({ id }); else over(id); }
  wake();
}
// The phone may take the graphics memory back, for example after a long rest. The screen then shows its still picture and asks again.
function over(id: number) { if (flows.delete(id)) self.postMessage({ id, failed: true, again: true }); }
function tick() {
  timer = 0;
  if (asleep) return;
  let any = false;
  const check = performance.now() - checked > 3000;
  if (check) checked = performance.now();
  for (const [id, { flow, on }] of flows) if (on) { flow.draw(seconds()); if (check && !flow.well()) over(id); else any = true; }
  if (any && !still) timer = next(tick);
}
const wake = () => { if (!timer) timer = next(tick); };

self.onmessage = ({ data }) => {
  if (data.canvas) {
    const flow = createFlow(data.canvas, SPEED);
    if (!flow) return self.postMessage({ id: data.id, failed: true });
    data.canvas.addEventListener('webglcontextlost', () => over(data.id));
    flow.size(data.width, data.height);
    flows.set(data.id, { flow, on: data.on });
    void dress().catch(() => {});
  } else if (data.look) { look = data.look; still = data.still; void dress().catch(() => {}); }
  else if (data.gone) flows.delete(data.gone);
  else if (data.asleep !== undefined) {
    asleep = data.asleep;
    if (!asleep && look) for (const [id, { flow }] of flows) { flow.draw(seconds()); if (!flow.well()) over(id); }
    wake();
  }
  else if (flows.has(data.id)) {
    const held = flows.get(data.id)!;
    if (data.width) held.flow.size(data.width, data.height);
    if (data.on !== undefined) held.on = data.on;
    wake();
  }
};

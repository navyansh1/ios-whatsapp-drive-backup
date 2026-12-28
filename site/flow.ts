// The same flow as in the app, a good deal quicker, behind the top of each page. The still picture in site.css remains without a graphics chip.
import { createFlow, type Flow } from '../app/src/flow-core';

const box = document.querySelector<HTMLElement>('.sky'), root = document.documentElement, calm = matchMedia('(prefers-reduced-motion: reduce)');
if (box && !calm.matches) {
  const seconds = () => performance.now() / 1000 + 40, resting = () => !seen || document.hidden;
  let seen = true, frame = 0, tries = 5, checked = 0, canvas: HTMLCanvasElement | null = null, flow: Flow | null = null, dressed = false;

  const start = () => {
    canvas = document.createElement('canvas');
    canvas.addEventListener('webglcontextlost', over);
    flow = createFlow(canvas, 2.2);
    if (!flow) return;
    size();
    box.append(canvas);
    void dress().catch(over);
  };
  // iPhones take the graphics memory back at times. The still picture shows at once, and the moving one returns when it can.
  const over = () => {
    if (!canvas) return;
    canvas.removeEventListener('webglcontextlost', over);
    canvas.remove();
    [canvas, flow, dressed] = [null, null, false];
    if (tries-- > 0) setTimeout(start, 1500);
  };
  const size = () => {
    const width = Math.round(Math.min(1100, box.clientWidth)), height = Math.round(width * box.clientHeight / box.clientWidth);
    if (!flow || !canvas || (canvas.width === width && canvas.height === height)) return;       // Safari also says "resize" while scrolling, and a new size starts empty
    flow.size(width, height);
    if (dressed) flow.draw(seconds());
  };
  const draw = () => {
    frame = 0;
    if (resting() || !dressed) return;
    flow!.draw(seconds());
    if (performance.now() - checked > 3000) { checked = performance.now(); if (!flow!.well()) return over(); }
    frame = requestAnimationFrame(draw);
  };
  const wake = () => {
    if (resting() || !dressed) return;
    flow!.draw(seconds());
    if (!flow!.well()) return over();
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(draw);
  };
  const dress = async () => {
    const theme = root.dataset.theme, picture = new Image(), mine = canvas;
    picture.src = `/looks/${theme}.webp`;
    await picture.decode();
    // The page shows the middle of a wide picture, so cut that part out for the shape of this screen.
    const part = document.createElement('canvas'), shape = box.clientWidth / box.clientHeight, wide = Math.min(picture.naturalWidth, picture.naturalHeight * shape), high = Math.min(picture.naturalHeight, picture.naturalWidth / shape);
    [part.width, part.height] = [Math.round(wide), Math.round(high)];
    part.getContext('2d')!.drawImage(picture, (picture.naturalWidth - wide) / 2, 0, wide, high, 0, 0, part.width, part.height);
    if (root.dataset.theme !== theme || !flow || canvas !== mine) return;
    const paper = getComputedStyle(root).getPropertyValue('--paper').trim();
    flow.picture(part, [1, 3, 5].map(i => parseInt(paper.slice(i, i + 2), 16) / 255), seconds());
    flow.draw(seconds());
    if (!flow.well()) return over();
    dressed = true;
    canvas!.classList.add('on');
    wake();
  };
  start();
  addEventListener('resize', size);
  addEventListener('pageshow', wake);
  new MutationObserver(() => { if (flow) void dress().catch(over); }).observe(root, { attributeFilter: ['data-theme'] });
  new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; wake(); }).observe(box);
  document.addEventListener('visibilitychange', wake);
}

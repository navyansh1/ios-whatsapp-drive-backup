// The same slow flow as in the app, behind the top of each page. The still picture in site.css remains without a graphics chip.
import { createFlow } from '../app/src/flow-core';

const box = document.querySelector<HTMLElement>('.sky'), root = document.documentElement, calm = matchMedia('(prefers-reduced-motion: reduce)');
if (box && !calm.matches) {
  const canvas = document.createElement('canvas'), flow = createFlow(canvas), seconds = () => performance.now() / 1000 + 40;
  let seen = true, frame = 0;
  const draw = () => { frame = 0; flow!.draw(seconds()); if (seen && !document.hidden) frame = requestAnimationFrame(draw); };
  const wake = () => { if (!frame && seen && !document.hidden) frame = requestAnimationFrame(draw); };
  const dress = async () => {
    const theme = root.dataset.theme, picture = new Image();
    picture.src = `/looks/${theme}.webp`;
    await picture.decode();
    // The page shows the middle of a wide picture, so cut that part out for the shape of this screen.
    const part = document.createElement('canvas'), shape = box.clientWidth / box.clientHeight, wide = Math.min(picture.naturalWidth, picture.naturalHeight * shape), high = Math.min(picture.naturalHeight, picture.naturalWidth / shape);
    [part.width, part.height] = [Math.round(wide), Math.round(high)];
    part.getContext('2d')!.drawImage(picture, (picture.naturalWidth - wide) / 2, 0, wide, high, 0, 0, part.width, part.height);
    if (root.dataset.theme !== theme) return;
    const paper = getComputedStyle(root).getPropertyValue('--paper').trim();
    flow!.picture(part, [1, 3, 5].map(i => parseInt(paper.slice(i, i + 2), 16) / 255), seconds());
    flow!.draw(seconds());
    canvas.classList.add('on');
    wake();
  };
  if (flow) {
    const size = () => flow.size(Math.round(Math.min(1100, box.clientWidth)), Math.round(Math.min(1100, box.clientWidth) * box.clientHeight / box.clientWidth));
    size();
    box.append(canvas);
    void dress();
    addEventListener('resize', size);
    new MutationObserver(() => void dress()).observe(root, { attributeFilter: ['data-theme'] });
    new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; wake(); }).observe(box);
    document.addEventListener('visibilitychange', wake);
  }
}

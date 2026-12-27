// An iPhone tells a Home Screen app that it is one status bar shorter than the screen. Measure the screen instead.
const root = document.documentElement;
const home = (navigator as { standalone?: boolean }).standalone === true;

function measure() {
  const upright = innerHeight > innerWidth, sides = [screen.width, screen.height].sort((a, b) => a - b);
  const [width, height] = upright ? sides : [sides[1], sides[0]];
  const short = home && innerWidth === width && height - innerHeight < 100;     // more than that is the keyboard
  root.classList.toggle('tall', short);
  if (short) root.style.setProperty('--H', `${height}px`);
}
// The size of the status bar arrives a moment late and without any event, so look a few times.
measure();
for (const wait of [0, 60, 200, 500, 1200, 2500]) setTimeout(measure, wait);
for (const name of ['resize', 'pageshow', 'load']) addEventListener(name, measure);
addEventListener('orientationchange', () => setTimeout(measure, 300));

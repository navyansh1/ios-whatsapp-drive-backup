// Switching the theme changes the page and the phones together.
const row = document.querySelector('.themes'), buttons = [...row.querySelectorAll('button')], shots = document.querySelectorAll('.phones img');
const folder = shots[0].getAttribute('src').replace(/[^/]+$/, '');          // each language has its own
const names = ['chat', 'list', 'media'], mark = row.appendChild(document.createElement('span'));
const place = () => { const on = row.querySelector('[aria-pressed=true]'); mark.style.width = `${on.offsetWidth}px`; mark.style.transform = `translateX(${on.offsetLeft}px)`; };
place();
addEventListener('resize', place);
document.fonts?.ready.then(place);

async function pick(button) {
  const { theme } = button.dataset;
  // Fetch the new screenshots first, so nothing flashes white during the change.
  const files = names.map(name => `${folder}${theme}-${name}.webp`);
  await Promise.all([...files, `/looks/${theme}.webp`].map(src => { const image = new Image(); image.src = src; return image.decode().catch(() => {}); }));
  buttons.forEach(other => other.setAttribute('aria-pressed', String(other === button)));
  place();
  const apply = () => { document.documentElement.dataset.theme = theme; shots.forEach((image, i) => { image.src = files[i]; }); };
  if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(apply); else apply();
}
buttons.forEach(button => button.addEventListener('click', () => pick(button)));

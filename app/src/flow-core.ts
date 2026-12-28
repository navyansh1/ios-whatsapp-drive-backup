// Lets a still picture of sky or water flow through itself, slowly and without end, like smoke.
// Two copies are carried along by a slowly changing current. While one fades out it starts over unseen, so
// the movement never stops, turns back or jumps, and the picture keeps its own colours.
const SHADER = `precision highp float;
uniform sampler2D now, next; uniform float t, mixing; uniform vec2 size; uniform vec3 paper;
float dots(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.);
  return mix(mix(dots(i), dots(i + vec2(1, 0)), f.x), mix(dots(i + vec2(0, 1)), dots(i + vec2(1, 1)), f.x), f.y); }
float hills(vec2 p) { return .62 * noise(p + vec2(t * .044, t * .026)) + .38 * noise(p * 1.9 - vec2(t * .034, -t * .05) + 7.3); }
vec2 current(vec2 p) { const float e = .05; return vec2(hills(p + vec2(0, e)) - hills(p - vec2(0, e)), hills(p - vec2(e, 0)) - hills(p + vec2(e, 0))) / (2. * e); }
vec3 look(vec2 u) { u = 1. - abs(1. - mod(u, 2.)); return mix(texture2D(now, u).rgb, texture2D(next, u).rgb, mixing); }
void main() {
  vec2 u = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y) / size, p = u * vec2(1.7, 1.9);
  float calm = 1. - smoothstep(.62, 1., u.y);
  vec2 way = (current(p) + vec2(.16, .05)) * calm, seat = vec2(.5 + (u.x - .5) * .8, .03 + u.y * .95);
  float beat = t * .062 + noise(p * .9 + 3.1) * .6, a = fract(beat), b = fract(beat + .5), w = abs(1. - 2. * a);
  vec3 c = mix(look(seat + way * (a - .5) * .42), look(seat + way * (b - .5) * .42 + vec2(.07, 0.)), w);
  gl_FragColor = vec4(mix(c, paper, smoothstep(.72, 1., u.y)), 1.);
}`;

export interface Flow { size(width: number, height: number): void; picture(image: TexImageSource, paper: number[], at: number): void; draw(at: number): void; well(): boolean }

export function createFlow(canvas: HTMLCanvasElement | OffscreenCanvas, speed = 1): Flow | null {
  // See-through, so the still picture behind shows if the phone takes the graphics memory back. An opaque canvas would turn black.
  const gl = canvas.getContext('webgl', { alpha: true, antialias: false, depth: false, stencil: false, powerPreference: 'low-power' }) as WebGLRenderingContext | null;
  if (!gl) return null;
  const program = gl.createProgram()!;
  for (const [type, code] of [[gl.VERTEX_SHADER, 'attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }'], [gl.FRAGMENT_SHADER, SHADER]] as const) {
    const part = gl.createShader(type)!;
    gl.shaderSource(part, code);
    gl.compileShader(part);
    gl.attachShader(program, part);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const corner = gl.getAttribLocation(program, 'p');
  gl.enableVertexAttribArray(corner);
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
  const at = Object.fromEntries(['now', 'next', 't', 'mixing', 'size', 'paper'].map(name => [name, gl.getUniformLocation(program, name)]));
  const fill = (unit: number, image: TexImageSource) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, slots[unit]);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
    for (const [key, value] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, key, value);
  };
  const slots = [gl.createTexture(), gl.createTexture()];
  gl.uniform1i(at.now, 0);
  gl.uniform1i(at.next, 1);
  let shown: { image: TexImageSource; paper: number[] } | null = null, coming: { image: TexImageSource; paper: number[]; from: number } | null = null;
  return {
    size(width, height) { canvas.width = width; canvas.height = height; gl.viewport(0, 0, width, height); gl.uniform2f(at.size, width, height); },
    picture(image, paper, time) {
      if (shown?.image === image || coming?.image === image) return;
      if (!shown) { shown = { image, paper }; fill(0, image); fill(1, image); return; }
      if (coming) { shown = coming; fill(0, coming.image); }
      coming = { image, paper, from: time };             // the old theme melts into the new one
      fill(1, image);
    },
    draw(time) {
      if (!shown) return;
      let part = coming ? Math.min(1, (time - coming.from) / 0.9) : 0;
      if (coming && part === 1) { shown = coming; fill(0, coming.image); coming = null; part = 0; }
      const smooth = part * part * (3 - 2 * part), to = coming?.paper ?? shown.paper;
      gl.uniform1f(at.t, time * speed);
      gl.uniform1f(at.mixing, smooth);
      gl.uniform3fv(at.paper, shown.paper.map((v, i) => v + (to[i] - v) * smooth));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    /** Right after drawing: is there really a picture? A lost one, or one that never arrived, reads as pure black. */
    well() {
      if (gl.isContextLost()) return false;
      const dot = new Uint8Array(4), { width, height } = canvas;
      return [.35, .6, .9].some(up => { gl.readPixels(width >> 1, Math.floor(height * up), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot); return dot[0] + dot[1] + dot[2] > 0; });
    },
  };
}

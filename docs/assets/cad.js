// Tele-Advisor Astra uses world coordinates in millimetres, with Z pointing up.
const vertexSource = `
  attribute vec3 position;
  attribute vec3 normal;
  uniform vec3 offset;
  uniform mat3 view;
  uniform vec2 zoom;
  varying vec3 n;
  varying vec3 pos;
  void main() {
    vec3 p = view * (position + offset);
    gl_Position = vec4(p.xy * zoom, -p.z / 400., 1.);
    n = view * normal;
    pos = position;
  }
`;

const fragmentSource = `
  precision highp float;
  varying vec3 n;
  varying vec3 pos;
  uniform vec3 color;
  uniform bool screen;
  uniform sampler2D home;
  void main() {
    vec3 face = normalize(n);
    if (face.z < 0.) face = -face;
    vec3 light = normalize(vec3(-.4, .74, .54));
    float key = max(0., dot(face,light));
    float shine = max(0., dot(face,normalize(light+vec3(0.,0.,1.))));
    vec3 tint = color * (.62 + .17*face.y + .29*key + .065*face.z);
    tint += vec3(.04,.06,.11) * pow(1.-face.z,2.) + vec3(.025,.035,.05);
    tint += .125 * pow(shine,24.);
    tint *= .90+.08*smoothstep(5.,85.,pos.z)+.04*smoothstep(80.,250.,pos.z);
    if (screen) {
      float v = dot(pos.yz - vec2(72.,175.5), vec2(.42261826,.90630779));
      tint = texture2D(home,vec2(.5+pos.x/86.94, .5-v/154.56)).rgb;
    }
    gl_FragColor = vec4(tint, 1.);
  }
`;

function createProgram(gl) {
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, vertexSource], [gl.FRAGMENT_SHADER, fragmentSource]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  return program;
}

function prepare(gl, [id,hex,explode,points,faces]) {
  const decode = value => Uint8Array.from(atob(value), c => c.charCodeAt(0)).buffer;
  const vertices = new Float32Array(decode(points));
  const indices = new Uint32Array(decode(faces));
  const data = new Float32Array(indices.length * 6);
  const bounds = [[Infinity,Infinity,Infinity], [-Infinity,-Infinity,-Infinity]];
  for (let j=0; j<vertices.length; j++) {
    bounds[0][j%3] = Math.min(bounds[0][j%3],vertices[j]);
    bounds[1][j%3] = Math.max(bounds[1][j%3],vertices[j]);
  }
  let index = 0;
  for (let j=0; j<indices.length; j+=3) {
    const [a,b,c] = Array.from(indices.subarray(j,j+3), i => vertices.subarray(3*i,3*i+3));
    const u = b.map((x,i) => x-a[i]);
    const v = c.map((x,i) => x-a[i]);
    const normal = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]];
    const scale = Math.hypot(...normal) || 1;
    for (const point of [a, b, c]) {
      data.set(point, index);
      data.set(normal.map(x => x/scale), index+3);
      index += 6;
    }
  }
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
  const color = hex.match(/\w\w/g).map(v => parseInt(v,16)/255);
  return {buffer, count:indices.length, color, explode, bounds, screen:id==='display' && hex==='ddebfd'};
}

async function mount(stage) {
  const canvas = stage.querySelector('canvas');
  const gl = canvas.getContext('webgl', {alpha:true, antialias:true, powerPreference:'low-power'});
  if (!gl) return;
  const res = await fetch(new URL('astra.json', import.meta.url));
  if (!res.ok) throw Error('CAD mesh unavailable');
  const data = await res.json();
  const program = createProgram(gl);
  // Replace the original display placeholders with the Qt home screen.
  const parts = data.filter(([id],i) => !(id==='display' && i>=32)).map(p => prepare(gl,p));
  const home = document.querySelector('#qt-home');
  await home.decode();
  const texture = document.createElement('canvas');
  texture.width = 1024;
  texture.height = 2048;
  texture.getContext('2d').drawImage(home,0,0,texture.width,texture.height);
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,texture);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  const slots = {};
  for (const name of ['position','normal']) {
    slots[name] = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(slots[name]);
  }
  for (const name of ['zoom','view','color','offset','screen']) {
    slots[name] = gl.getUniformLocation(program,name);
  }
  gl.enable(gl.DEPTH_TEST);
  const views = {
    front: [2.43, 0.37],
    side: [1.59, 0.09],
    rear: [.61, .46],
    parts: [2.21, .48]
  };
  let yaw, pitch, mode, drag;

  function render() {
    const width = canvas.width, height = canvas.height;
    gl.viewport(0, 0, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const a = Math.cos(yaw), b = Math.sin(yaw);
    const c = Math.cos(pitch), d = Math.sin(pitch);
    const rows = [[-a,b,0], [-b*d,-a*d,c], [b*c,a*c,d]];
    gl.uniformMatrix3fv(slots.view, false, [0,1,2].flatMap(i => rows.map(row => row[i])));
    // Fit the projected part bounds so the exploded view also fits narrow screens.
    const offset = part => mode === 'parts' ? part.explode : [0,0,0];
    const limits = rows.map(row => [0,1].map(side => {
      const values = parts.map(part => row.reduce((sum,v,i) => {
        const edge = v < 0 ? 1-side : side;
        return sum+v*(part.bounds[edge][i]+offset(part)[i]);
      },0));
      return side ? Math.max(...values) : Math.min(...values);
    }));
    const [w,h] = limits.map(([min,max]) => max-min);
    const scale = .935 * Math.min(width/w,height/h);
    gl.uniform2f(slots.zoom, 2*scale/width, 2*scale/height);
    const center = [0,1,2].map(i => rows.reduce((sum,row,k) =>
      sum+row[i]*(limits[k][0]+limits[k][1])/2,0));
    for (const part of parts) {
      gl.bindBuffer(gl.ARRAY_BUFFER,part.buffer);
      gl.vertexAttribPointer(slots.position,3,gl.FLOAT,false,24,0);
      gl.vertexAttribPointer(slots.normal,3,gl.FLOAT,false,24,12);
      gl.uniform3fv(slots.offset, offset(part).map((v,i) => v-center[i]));
      gl.uniform3fv(slots.color, part.color);
      gl.uniform1i(slots.screen, part.screen);
      gl.drawArrays(gl.TRIANGLES,0,part.count);
    }
  }

  const buttons = stage.querySelectorAll('button[data-view]');
  function select(name) {
    mode = name;
    [yaw,pitch] = views[mode];
    for (const button of buttons) button.setAttribute('aria-pressed', button.dataset.view === name);
    render();
  }
  for (const button of buttons) button.addEventListener('click', () => select(button.dataset.view));
  canvas.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0) return;
    canvas.setPointerCapture(e.pointerId);
    drag = {x:e.clientX, y:e.clientY, yaw, pitch};
  });
  canvas.addEventListener('pointermove', e => {
    if (!drag || !canvas.hasPointerCapture(e.pointerId)) return;
    yaw = drag.yaw+(e.clientX-drag.x)*0.012;
    pitch = Math.min(1.4,Math.max(-1.4,drag.pitch+(e.clientY-drag.y)*0.012));
    render();
  });
  canvas.addEventListener('lostpointercapture', () => {drag = null;});
  canvas.addEventListener('keydown', e => {
    if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Home') return select('front');
    yaw += ({ArrowLeft:-.2, ArrowRight:.2})[e.key] || 0;
    pitch = Math.min(1.4, Math.max(-1.4, pitch+(({ArrowUp:.2, ArrowDown:-.2})[e.key] || 0)));
    render();
  });
  canvas.addEventListener('webglcontextlost', () => {stage.classList.remove('ready');});
  select('front');
  stage.classList.add('ready');
  new ResizeObserver(() => {
    const ratio = Math.min(2, Math.max(1.6, devicePixelRatio));
    canvas.width = Math.round(canvas.clientWidth*ratio);
    canvas.height = Math.round(canvas.clientHeight*ratio);
    render();
  }).observe(canvas);
}

const stage = document.querySelector('.cad');
const observer = new IntersectionObserver(entries => {
  if (!entries.some(e => e.isIntersecting)) return;
  observer.disconnect();
  mount(stage).catch(() => stage.classList.remove('ready'));
}, {rootMargin:'400px'});
observer.observe(stage);

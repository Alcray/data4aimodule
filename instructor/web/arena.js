import * as THREE from './three.js';
import { OrbitControls } from './OrbitControls.js';

const ROWS = 6, COLS = 7, CELL = 1.15;
const boardW = COLS * CELL + 0.5, boardH = ROWS * CELL + 0.5;
const colX = c => (c - 3) * CELL;
const rowY = r => (2.5 - r) * CELL + 0.3;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, window.innerWidth / window.innerHeight, 0.1, 100);
function fit() {
 camera.position.set(0,1.8,Math.max(12, 12 / camera.aspect, 12*window.innerHeight/Math.max(150,window.innerHeight-300)));
}
fit();

let renderer;
try {renderer = new THREE.WebGLRenderer({antialias:true,alpha:true})}catch{ renderer={domElement:document.createElement('canvas'),setSize(){},setPixelRatio(){},shadowMap:{},render(){},fallback:true} }
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.maxPolarAngle = Math.PI * 0.62;
controls.minDistance = 7;
controls.maxDistance = 65;
controls.target.set(0, 0.2, 0);

scene.add(new THREE.AmbientLight(0xffffff, 0.65));
const dir = new THREE.DirectionalLight(0xffffff, 1.3);
dir.position.set(6, 12, 10);
dir.castShadow = true;
scene.add(dir);
const rim = new THREE.DirectionalLight(0x38bdf8, 0.6);
rim.position.set(-8, 4, -6);
scene.add(rim);

const frameShape = new THREE.Shape();
const hw = boardW / 2, hh = boardH / 2, rad = 0.35;
frameShape.moveTo(-hw + rad, -hh);
frameShape.lineTo(hw - rad, -hh);
frameShape.quadraticCurveTo(hw, -hh, hw, -hh + rad);
frameShape.lineTo(hw, hh - rad);
frameShape.quadraticCurveTo(hw, hh, hw - rad, hh);
frameShape.lineTo(-hw + rad, hh);
frameShape.quadraticCurveTo(-hw, hh, -hw, hh - rad);
frameShape.lineTo(-hw, -hh + rad);
frameShape.quadraticCurveTo(-hw, -hh, -hw + rad, -hh);

for (let r = 0; r < ROWS; r++) {
  for (let c = 0; c < COLS; c++) {
    const hole = new THREE.Path();
    hole.absarc(colX(c), rowY(r) - 0.3, 0.44, 0, Math.PI * 2, true);
    frameShape.holes.push(hole);
  }
}

const frameGeo = new THREE.ExtrudeGeometry(frameShape, {
  depth: 0.46, bevelEnabled: true, bevelThickness: 0.07, bevelSize: 0.06, bevelSegments: 3
});
frameGeo.center();
const frameMesh = new THREE.Mesh(frameGeo, new THREE.MeshPhysicalMaterial({
  color: 0x6951d5, roughness: 0.22, metalness: 0.1, clearcoat: 0.85, clearcoatRoughness: 0.15
}));
frameMesh.position.set(0, 0.3, 0);
frameMesh.castShadow = true;
frameMesh.receiveShadow = true;
scene.add(frameMesh);

const stand = new THREE.Mesh(
  new THREE.BoxGeometry(boardW + 1.2, 0.45, 1.8),
  new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5, metalness: 0.3 })
);
stand.position.set(0, -hh - 0.05, 0);
stand.receiveShadow = true;
scene.add(stand);

const colZones = [];
const zoneGeo = new THREE.PlaneGeometry(CELL * 0.96, boardH + 2.0);
const zoneMat = new THREE.MeshBasicMaterial({ visible: false });
for (let c = 0; c < COLS; c++) {
  const m = new THREE.Mesh(zoneGeo, zoneMat);
  m.position.set(colX(c), 0.7, 0.35);
  m.userData.col = c;
  scene.add(m);
  colZones.push(m);
}

const discGeo = new THREE.CylinderGeometry(0.43, 0.43, 0.34, 32);
discGeo.rotateX(Math.PI / 2);
const matRed = new THREE.MeshPhysicalMaterial({ color: 0xef4444, roughness: 0.2, metalness: 0.1, clearcoat: 0.9 });
const matYellow = new THREE.MeshPhysicalMaterial({ color: 0xfacc15, roughness: 0.2, metalness: 0.1, clearcoat: 0.9 });
const matGhostRed = new THREE.MeshStandardMaterial({ color: 0xef4444, transparent: true, opacity: 0.48 });
const matGhostYellow = new THREE.MeshStandardMaterial({ color: 0xfacc15, transparent: true, opacity: 0.48 });

const ghostDisc = new THREE.Mesh(discGeo, matGhostRed);
ghostDisc.position.set(0, hh + 1.0, 0);
ghostDisc.visible = false;
scene.add(ghostDisc);

const lastRing = new THREE.Mesh(
  new THREE.TorusGeometry(0.45, 0.045, 12, 32),
  new THREE.MeshBasicMaterial({ color: 0xffffff })
);
lastRing.visible = false;
scene.add(lastRing);

let board = Array.from({ length: ROWS }, () => Array(COLS).fill(0));
let discMeshes = Array.from({ length: ROWS }, () => Array(COLS).fill(null));
let falling = [];
window.humanSide = 1;
let turn = 1, done = false, busy = false, hoveredCol = -1;

function spawnDisc(r, c, player) {
  const mesh = new THREE.Mesh(discGeo, player === 1 ? matRed : matYellow);
  mesh.position.set(colX(c), hh + 1.3, 0);
  mesh.castShadow = true;
  scene.add(mesh);
  discMeshes[r][c] = mesh;
  falling.push({ mesh, targetY: rowY(r), vy: 0 });
}

function clearBoard3D() {
  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      if (discMeshes[r][c]) { scene.remove(discMeshes[r][c]); discMeshes[r][c] = null; }
    }
  }
  falling = [];
  lastRing.visible = false;
}

function syncBoard3D(newBoard, lastPos) {
  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      if (newBoard[r][c] !== 0 && !discMeshes[r][c]) spawnDisc(r, c, newBoard[r][c]);
    }
  }
  board = newBoard;
  if (lastPos) {
    lastRing.position.set(colX(lastPos[1]), rowY(lastPos[0]), 0.27);
    lastRing.visible = true;
  }
}


const $=id=>document.getElementById(id), en=localStorage.getItem('lang')==='en',t=(a,b)=>en?b:a;
const sel=$('teamSelect'),status=$('status');
document.documentElement.lang=t('ru','en');
$('back').textContent=t('← Рейтинг','← Leaderboard');
$('first').textContent=t('Я начинаю','Play first');
$('second').textContent=t('Модель начинает','Model first');
let game=null,seq=0;
function show(){
  if(renderer.fallback){
    $('flat').hidden=false;$('flat').replaceChildren();
    board.flat().forEach((v,i)=>{const cell=document.createElement('i');if(v)cell.style.background=v===1?'#ef4444':'#facc15';cell.onclick=()=>move(i%7);$('flat').append(cell)})
  }
  Array.from($('keys').children).forEach((b,i)=>b.disabled=busy||done||!game||board[0][i]!==0)
}
for(let i=0;i<7;i++){const b=document.createElement('button');b.textContent=i;b.onclick=()=>move(i);$('keys').append(b)}
async function request(endpoint,body){
 const id=++seq;busy=true;ghostDisc.visible=false;show();status.textContent=t('Подождите…','Thinking…');
 try{
 const r=await fetch('/api/play/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(10000)});
 const d=await r.json();if(seq!==id)return;
 if(!r.ok)throw Error();
 game=d;
 for(const [r,c,p] of d.moves)spawnDisc(r,c,p);
 syncBoard3D(d.board,d.moves.at(-1));turn=window.humanSide;done=d.result!==null;
 status.textContent=done?(d.result===0?t('Ничья','Draw'):d.result===turn?t('Вы победили!','You win!'):t('Модель победила','Model wins')):t('Ваш ход · ','Your turn · ')+(turn===1?t('красные','red'):t('жёлтые','yellow'));
 }catch{if(id===seq){done=true;status.textContent=t('Начните новую игру','Start a new game')}}
 finally{if(seq===id){busy=false;show()}}
}
function reset(side){
 if(!sel.value)return;
 clearBoard3D();board=Array.from({length:6},()=>Array(7).fill(0));done=false;game=null;window.humanSide=side;
 ghostDisc.material=side===1?matGhostRed:matGhostYellow;
 request('start',{team:sel.value,human_side:side})
}
function move(col){
 if(!game||busy||done||board[0][col]!==0)return;
 request('move',{game:game.game,ply:game.ply,col})
}
$('first').onclick=()=>reset(1);$('second').onclick=()=>reset(-1);sel.onchange=()=>reset(window.humanSide);
async function loadTeams(){
 try{
 const {teams}=await (await fetch('/api/leaderboard')).json();
 if(!teams.length){status.textContent=t('Модели появятся после первой проверки.','Models appear after the first evaluation.');setTimeout(loadTeams,4000);return}
 for(const team of teams)sel.add(new Option(team,team));
 reset(1)
 }catch{status.textContent=t('Переподключение…','Reconnecting…');setTimeout(loadTeams,4000)}
}
show();loadTeams();
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downPos = { x: 0, y: 0 };

function hitColumn(e) {
  pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
  pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(colZones);
  return hits.length ? hits[0].object.userData.col : -1;
}

renderer.domElement.addEventListener('pointermove', e => {
  const team = document.getElementById('teamSelect').value;
  hoveredCol = hitColumn(e);
  if (team && hoveredCol >= 0 && !done && !busy && turn === window.humanSide && board[0][hoveredCol] === 0) {
    ghostDisc.position.x = colX(hoveredCol);
    ghostDisc.visible = true;
    renderer.domElement.style.cursor = 'pointer';
  } else {
    ghostDisc.visible = false;
    renderer.domElement.style.cursor = 'grab';
  }
});

renderer.domElement.addEventListener('pointerdown', e => { downPos = { x: e.clientX, y: e.clientY }; });
renderer.domElement.addEventListener('pointerup', e => {
  if (Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y) < 6) {
    const col = hitColumn(e);
    if (col >= 0) move(col);
  }
});

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  fit();camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

function animate() {
  requestAnimationFrame(animate);
  for (let i = falling.length - 1; i >= 0; i--) {
    const f = falling[i];
    f.vy -= 0.032;
    f.mesh.position.y += f.vy;
    if (f.mesh.position.y <= f.targetY) {
      f.mesh.position.y = f.targetY;
      if (Math.abs(f.vy) > 0.08) f.vy = -f.vy * 0.28;
      else falling.splice(i, 1);
    }
  }
  controls.update();
  renderer.render(scene, camera);
}

if(!renderer.fallback)animate();
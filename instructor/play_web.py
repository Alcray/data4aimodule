#!/usr/bin/env python3
"""
Standalone interactive 3D Three.js Connect-4 UI (zero extra Python dependencies!).

Usage:
    python play_web.py baseline_data.npz
    # Opens http://127.0.0.1:8080 in your browser — click columns to drop 3D discs!
"""

from __future__ import annotations

import argparse
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np

import connect4 as c4
import model as m

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Connect-4 3D Arena — Play vs Your Model</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; overflow: hidden; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: radial-gradient(circle at 50% 25%, #1e293b 0%, #090d16 80%); color: #f8fafc; }
  #hud { position: fixed; top: 16px; left: 50%; transform: translateX(-50%); z-index: 10; display: flex; flex-direction: column; align-items: center; gap: 8px; pointer-events: none; width: min(94vw, 760px); }
  .bar { pointer-events: auto; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: center; background: rgba(15, 23, 42, 0.78); backdrop-filter: blur(10px); border: 1px solid rgba(148,163,184,0.22); padding: 10px 16px; border-radius: 14px; box-shadow: 0 10px 30px rgba(0,0,0,0.4); }
  .title { font-weight: 800; font-size: 16px; letter-spacing: -0.3px; margin-right: 6px; }
  button { background: #2563eb; color: #fff; border: none; padding: 8px 14px; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 13px; transition: background 0.15s; }
  button:hover { background: #1d4ed8; }
  button.sec { background: #334155; }
  button.sec:hover { background: #475569; }
  #status { font-size: 16px; font-weight: 700; color: #38bdf8; text-shadow: 0 2px 10px rgba(0,0,0,0.6); }
  #probsWrap { position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); z-index: 10; display: flex; gap: 10px; background: rgba(15,23,42,0.75); backdrop-filter: blur(8px); border: 1px solid rgba(148,163,184,0.2); padding: 10px 16px; border-radius: 12px; }
  .pcol { display: flex; flex-direction: column; align-items: center; width: 52px; font-size: 11px; color: #cbd5e1; cursor: pointer; }
  .pbar-bg { width: 16px; height: 44px; background: #1e293b; border-radius: 6px; display: flex; align-items: flex-end; overflow: hidden; margin-bottom: 4px; }
  .pbar { width: 100%; background: linear-gradient(180deg, #38bdf8, #2563eb); transition: height 0.25s; }
  .hint { position: fixed; bottom: 96px; left: 50%; transform: translateX(-50%); font-size: 12px; color: #94a3b8; pointer-events: none; }
</style>
</head>
<body>
<div id="hud">
  <div class="bar">
    <span class="title" id="modelName">Connect-4 3D</span>
    <button onclick="resetGame(1)">New Game (You Red)</button>
    <button class="sec" onclick="resetGame(-1)">New Game (AI First)</button>
  </div>
  <div id="status">Click any column on the 3D board to drop a disc!</div>
</div>
<div class="hint">Click column to drop · Drag to rotate camera · Scroll to zoom</div>
<div id="probsWrap"></div>

<script type="importmap">
{
  "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"
  }
}
</script>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const ROWS = 6, COLS = 7, CELL = 1.15;
const boardW = COLS * CELL + 0.5, boardH = ROWS * CELL + 0.5;
const colX = c => (c - 3) * CELL;
const rowY = r => (2.5 - r) * CELL + 0.3;

// Scene setup
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, window.innerWidth / window.innerHeight, 0.1, 100);
camera.position.set(0, 1.8, 12.2);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.maxPolarAngle = Math.PI * 0.62;
controls.minDistance = 7;
controls.maxDistance = 18;
controls.target.set(0, 0.2, 0);

// Lighting
scene.add(new THREE.AmbientLight(0xffffff, 0.65));
const dir = new THREE.DirectionalLight(0xffffff, 1.3);
dir.position.set(6, 12, 10);
dir.castShadow = true;
scene.add(dir);
const rim = new THREE.DirectionalLight(0x38bdf8, 0.6);
rim.position.set(-8, 4, -6);
scene.add(rim);

// Build 3D Connect-4 frame with real circular holes via ExtrudeGeometry!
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
const frameMat = new THREE.MeshPhysicalMaterial({
  color: 0x1d4ed8, roughness: 0.22, metalness: 0.1, clearcoat: 0.85, clearcoatRoughness: 0.15
});
const frameMesh = new THREE.Mesh(frameGeo, frameMat);
frameMesh.position.set(0, 0.3, 0);
frameMesh.castShadow = true;
frameMesh.receiveShadow = true;
scene.add(frameMesh);

// Wooden/dark base stand
const baseMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5, metalness: 0.3 });
const stand = new THREE.Mesh(new THREE.BoxGeometry(boardW + 1.2, 0.45, 1.8), baseMat);
stand.position.set(0, -hh - 0.05, 0);
stand.receiveShadow = true;
scene.add(stand);

// Invisible column hitboxes for crisp clicking & hovering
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

// Disc geometry & materials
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

// Highlight ring for last played move
const ringGeo = new THREE.TorusGeometry(0.45, 0.045, 12, 32);
const ringMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
const lastRing = new THREE.Mesh(ringGeo, ringMat);
lastRing.visible = false;
scene.add(lastRing);

// Game & animation state
let board = Array.from({ length: ROWS }, () => Array(COLS).fill(0));
let discMeshes = Array.from({ length: ROWS }, () => Array(COLS).fill(null));
let falling = [];
let humanSide = 1, turn = 1, gameOver = false, busy = false, hoveredCol = -1;

function spawnDisc(r, c, player) {
  const mesh = new THREE.Mesh(discGeo, player === 1 ? matRed : matYellow);
  mesh.position.set(colX(c), hh + 1.3, 0);
  mesh.castShadow = true;
  scene.add(mesh);
  discMeshes[r][c] = mesh;
  falling.push({ mesh, targetY: rowY(r), vy: 0, r, c });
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
      if (newBoard[r][c] !== 0 && !discMeshes[r][c]) {
        spawnDisc(r, c, newBoard[r][c]);
      }
    }
  }
  board = newBoard;
  if (lastPos) {
    lastRing.position.set(colX(lastPos[1]), rowY(lastPos[0]), 0.27);
    lastRing.visible = true;
  }
}

function renderProbs(probs) {
  const wrap = document.getElementById('probsWrap');
  wrap.innerHTML = '';
  for (let c = 0; c < COLS; c++) {
    const p = probs ? probs[c] : 0;
    const div = document.createElement('div');
    div.className = 'pcol';
    div.onclick = () => humanMove(c);
    div.innerHTML = `<div class="pbar-bg"><div class="pbar" style="height:${Math.round(p * 100)}%"></div></div><div>c${c}: ${probs ? Math.round(p*100)+'%' : '-'}</div>`;
    wrap.appendChild(div);
  }
}

async function humanMove(col) {
  if (gameOver || busy || turn !== humanSide || board[0][col] !== 0) return;
  busy = true;
  ghostDisc.visible = false;
  // Optimistically drop human disc immediately so animation feels snappy!
  let landR = -1;
  for (let r = ROWS - 1; r >= 0; r--) { if (board[r][col] === 0) { landR = r; break; } }
  if (landR >= 0) { board[landR][col] = humanSide; spawnDisc(landR, col, humanSide); }

  const sendBoard = board.map(row => row.slice());
  if (landR >= 0) sendBoard[landR][col] = 0; // server applies col itself

  document.getElementById('status').textContent = 'AI is thinking...';
  const resp = await fetch('/move', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ board: sendBoard, human_side: humanSide, col })
  });
  const data = await resp.json();
  setTimeout(() => {
    syncBoard3D(data.board, data.last_pos);
    renderProbs(data.ai_probs);
    gameOver = data.done;
    turn = data.turn;
    document.getElementById('status').textContent = data.status;
    busy = false;
  }, 240);
}

window.resetGame = async function(side) {
  humanSide = side;
  clearBoard3D();
  board = Array.from({ length: ROWS }, () => Array(COLS).fill(0));
  turn = 1; gameOver = false; busy = false;
  ghostDisc.material = humanSide === 1 ? matGhostRed : matGhostYellow;
  renderProbs(null);
  if (humanSide === -1) {
    busy = true;
    document.getElementById('status').textContent = 'AI is making first move...';
    const resp = await fetch('/move', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ board, human_side: humanSide, col: null })
    });
    const data = await resp.json();
    syncBoard3D(data.board, data.last_pos);
    renderProbs(data.ai_probs);
    gameOver = data.done;
    turn = data.turn;
    document.getElementById('status').textContent = data.status;
    busy = false;
  } else {
    document.getElementById('status').textContent = 'Your turn! Click any column.';
  }
};

// Raycasting for hover & click (distinguishing drag from click)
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
  hoveredCol = hitColumn(e);
  if (hoveredCol >= 0 && !gameOver && !busy && turn === humanSide && board[0][hoveredCol] === 0) {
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
    if (col >= 0) humanMove(col);
  }
});

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

function animate() {
  requestAnimationFrame(animate);
  // Gravity + bounce animation for falling discs
  for (let i = falling.length - 1; i >= 0; i--) {
    const f = falling[i];
    f.vy -= 0.032;
    f.mesh.position.y += f.vy;
    if (f.mesh.position.y <= f.targetY) {
      f.mesh.position.y = f.targetY;
      if (Math.abs(f.vy) > 0.08) {
        f.vy = -f.vy * 0.28;
      } else {
        falling.splice(i, 1);
      }
    }
  }
  controls.update();
  renderer.render(scene, camera);
}

fetch('/info').then(r => r.json()).then(d => {
  document.getElementById('modelName').textContent = 'Connect-4 3D · ' + d.name;
});
renderProbs(null);
animate();
</script>
</body>
</html>
"""


def _drop_abs(board: np.ndarray, col: int, player: int) -> tuple[np.ndarray, list[int]]:
    nxt = board.copy()
    for r in range(c4.ROWS - 1, -1, -1):
        if nxt[r, col] == 0:
            nxt[r, col] = player
            return nxt, [r, col]
    raise ValueError("Column full")


def main() -> None:
    parser = argparse.ArgumentParser(description="Play Connect-4 in 3D Three.js against your model.")
    parser.add_argument("dataset", nargs="?", help="Path to your .npz dataset")
    parser.add_argument("--bot", choices=["random", "tactical", "minimax3", "minimax4"], help="Play built-in bot")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    if args.bot:
        bots = {
            "random": c4.RandomBot(seed=42),
            "tactical": c4.TacticalBot(noise=0.0, seed=42),
            "minimax3": c4.MinimaxBot(depth=3, noise=0.0),
            "minimax4": c4.MinimaxBot(depth=4, noise=0.0),
        }
        policy = bots[args.bot]
        policy_name = policy.name
    elif args.dataset:
        boards, actions, stats = m.load_dataset(args.dataset)
        print(f"Training model on {args.dataset} ({stats['num_rows']} rows)...")
        policy, sec = m.train_policy(boards, actions, name=args.dataset)
        policy_name = f"Model({args.dataset}, {stats['num_rows']} rows)"
        print(f"Ready in {sec:.2f}s!")
    else:
        raise SystemExit("Pass a .npz dataset path or --bot <name>")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_json(self, obj: dict, code: int = 200):
            payload = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path == "/info":
                self._send_json({"name": policy_name})
            else:
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            board = np.array(req["board"], dtype=np.int8)
            human_side = int(req["human_side"])
            ai_side = -human_side
            col = req.get("col")
            last_pos = None
            ai_probs = None

            if col is not None:
                board, last_pos = _drop_abs(board, int(col), human_side)
                if c4.has_won(board, human_side):
                    return self._send_json({
                        "board": board.tolist(), "last_pos": last_pos, "ai_probs": None,
                        "done": True, "turn": ai_side, "status": "You win!"
                    })
                if not np.any(board[0] == 0):
                    return self._send_json({
                        "board": board.tolist(), "last_pos": last_pos, "ai_probs": None,
                        "done": True, "turn": ai_side, "status": "Draw!"
                    })

            canon = (board * ai_side).astype(np.int8)
            if hasattr(policy, "move_probabilities"):
                ai_probs = policy.move_probabilities(canon).tolist()
            ai_col = int(policy.act(canon))
            board, last_pos = _drop_abs(board, ai_col, ai_side)

            if c4.has_won(board, ai_side):
                status, done = "AI wins!", True
            elif not np.any(board[0] == 0):
                status, done = "Draw!", True
            else:
                status, done = f"AI played column {ai_col}. Your turn!", False

            self._send_json({
                "board": board.tolist(),
                "last_pos": last_pos,
                "ai_probs": ai_probs,
                "done": done,
                "turn": human_side,
                "status": status,
            })

    url = f"http://127.0.0.1:{args.port}"
    print(f"Open {url} in your browser to play 3D Connect-4! (Ctrl+C to stop)")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

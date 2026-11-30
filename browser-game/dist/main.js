import { Game } from './engine.js';
import { CameraInput } from './camera.js';

const $ = id => document.getElementById(id);
const storageKey = 'fruit-ninja-cam.records.v1';
const levels = ['Easy', 'Medium', 'Hard', 'Zen'];
let category = 'Classic';
let phase = 'menu';
let session = 0;
let current;
let activePointer = null;
let frame = 0;
let cameraActive = false;
let memory = [];

function records() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(saved)) memory = saved.filter(r => r && typeof r.player === 'string' &&
      levels.includes(r.mode) && Number.isFinite(r.score) && Number.isFinite(r.bestStreak));
  } catch { /* Use session records when storage is unavailable. */ }
  return memory;
}
function saveRecord(result) {
  const rows = records().slice();
  const index = rows.findIndex(r => r.player === current.player && r.mode === current.mode);
  const previous = rows[index];
  const next = {player: current.player, mode: current.mode,
    score: Math.max(previous?.score ?? 0, result.score),
    bestStreak: Math.max(previous?.bestStreak ?? 0, result.bestStreak)};
  if (index === -1) rows.push(next);
  else rows[index] = next;
  memory = rows;
  try { localStorage.setItem(storageKey, JSON.stringify(rows)); } catch { /* Session only. */ }
  refreshProfiles();
}
function refreshProfiles() {
  const names = [...new Set(records().map(r => r.player))];
  $('profiles').replaceChildren(...names.sort().map(name => new Option(name)));
}
function showRanks() {
  const rows = records().filter(r => r.mode === $('rankMode').value)
    .sort((a,b) => b.score - a.score || b.bestStreak - a.bestStreak || a.player.localeCompare(b.player));
  const box = $('records');
  box.replaceChildren();
  if (!rows.length) { box.textContent = 'Finish a round to set the first score.'; return; }
  const table = document.createElement('table');
  const header = table.createTHead().insertRow();
  for (const title of ['Player', 'Score', 'Best streak']) {
    const cell = document.createElement('th'); cell.textContent = title; header.append(cell);
  }
  const body = table.createTBody();
  for (const r of rows) {
    const row = body.insertRow();
    for (const value of [r.player,r.score,r.bestStreak]) row.insertCell().textContent = value;
  }
  box.append(table);
}
function settingsHint() {
  const zen = category === 'Zen';
  $('level').disabled = zen;
  const lives = { Easy: 5, Medium: 3, Hard: 2 };
  const rules = zen ? '60 seconds. Unlimited misses. No bombs.' :
    lives[$('level').value] + ' lives. Miss a fruit or slice a bomb and you lose one.';
  $('hint').textContent = rules + ($('control').value === 'camera'
    ? ' Point and swipe your index finger.' : ' Drag across fruit to slice.');
}
function notice(message) {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}
function hud(stats) {
  $('score').textContent = stats.score;
  $('remaining').textContent = current.mode === 'Zen' ? stats.time + 's' : '♥ ' + stats.lives;
  $('streak').textContent = 'Best streak ' + stats.bestStreak;
}
function endRound(stats) {
  phase = 'over';
  camera.stop();
  cameraActive = false;
  saveRecord(stats);
  $('roundLabel').textContent = current.mode + ' · ' + current.player;
  $('roundTitle').textContent = current.mode === 'Zen' ? 'Time’s up!' : 'Game over';
  $('roundInfo').textContent = 'Score ' + stats.score + '  ·  Best streak ' + stats.bestStreak;
  $('again').textContent = 'Play again';
  $('round').showModal();
}
const game = new Game($('game'),hud,endRound);
const camera = new CameraInput($('video'), (x,y) => {
  if (phase === 'playing' && cameraActive) game.setPoint(x,y);
}, error => {
  if (!cameraActive) return;
  if (phase === 'loading') {
    $('control').value = 'pointer';
    settingsHint();
    toMenu(error.message);
    return;
  }
  cameraActive = false;
  camera.stop();
  $('video').hidden = true;
  pauseGame(error.message + ' Resume with mouse or touch.');
});
function toMenu(message = '') {
  session++;
  phase = 'menu';
  cancelAnimationFrame(frame);
  cameraActive = false;
  camera.stop();
  game.stop();
  activePointer = null;
  if ($('round').open) $('round').close();
  $('arena').hidden = true; $('video').hidden = true; $('menu').hidden = false;
  $('start').textContent = '▶  Play game';
  notice(message);
  $('start').focus();
}
async function start() {
  if (phase === 'loading') { toMenu(); return; }
  const token = ++session;
  if ($('round').open) $('round').close();
  $('menu').hidden = false; $('arena').hidden = true;
  phase = 'loading';
  notice('');
  current = { mode: category === 'Zen' ? 'Zen' : $('level').value,
    player: $('player').value.trim() || 'Guest' };
  cameraActive = $('control').value === 'camera';
  if (cameraActive) {
    $('start').textContent = 'Cancel';
    notice('Starting hand tracking. Allow camera access when your browser asks.');
    try {
      const ready = await camera.start();
      if (session !== token || !ready) return;
    } catch (error) {
      if (session === token) {
        $('control').value = 'pointer'; settingsHint();
        toMenu(error.message + ' Mouse / touch is selected so you can still play.');
      }
      return;
    }
  }
  notice('');
  $('menu').hidden = true; $('arena').hidden = false; $('video').hidden = !cameraActive;
  $('modeBadge').textContent = current.mode;
  $('playerTag').textContent = current.player;
  activePointer = null;
  phase = 'playing';
  game.start(current.mode);
  frame = requestAnimationFrame(loop);
}
function loop(now) {
  if (phase !== 'playing') return;
  if (cameraActive) camera.update(now);
  if (phase === 'playing') game.tick(now);
  if (phase === 'playing') frame = requestAnimationFrame(loop);
}
function pauseGame(reason = '') {
  if (phase !== 'playing' && phase !== 'paused') return;
  phase = 'paused';
  cancelAnimationFrame(frame);
  activePointer = null;
  game.setPoint(null);
  $('roundLabel').textContent = current.mode + ' · ' + current.player;
  $('roundTitle').textContent = 'Paused';
  $('roundInfo').textContent = reason;
  $('again').textContent = 'Resume';
  if (!$('round').open) $('round').showModal();
}
function resume() {
  if (phase !== 'paused') return;
  $('round').close(); game.resumeClock(); phase = 'playing';
  frame = requestAnimationFrame(loop);
}
const canvas = $('game');
function pointer(event) {
  if (phase !== 'playing' || cameraActive || event.pointerId !== activePointer) return;
  const rect = canvas.getBoundingClientRect();
  game.setPoint((event.clientX-rect.left)/rect.width,(event.clientY-rect.top)/rect.height);
}
canvas.onpointerdown = event => {
  if (phase !== 'playing' || cameraActive || activePointer !== null || event.button !== 0) return;
  activePointer = event.pointerId;
  canvas.setPointerCapture(activePointer); pointer(event);
};
canvas.onpointermove = pointer;
canvas.onlostpointercapture = canvas.onpointercancel = canvas.onpointerup = event => {
  if (event.pointerId === activePointer) { game.setPoint(null); activePointer = null; }
};
$('modes').onclick = event => {
  if (!event.target.dataset.mode) return;
  category = event.target.dataset.mode;
  for (const b of $('modes').children) b.setAttribute('aria-pressed',String(b === event.target));
  settingsHint();
};
$('level').onchange = $('control').onchange = settingsHint;
$('setup').onsubmit = event => { event.preventDefault(); start(); };
$('leaderboard').onclick = () => {
  $('rankMode').value = category === 'Zen' ? 'Zen' : $('level').value;
  showRanks(); $('scores').showModal();
};
$('rankMode').onchange = showRanks;
$('closeScores').onclick = () => $('scores').close();
$('again').onclick = () => phase === 'paused' ? resume() : start();
$('back').onclick = () => toMenu();
$('pause').onclick = () => pauseGame();
$('round').oncancel = event => { event.preventDefault(); if (phase === 'paused') resume(); else toMenu(); };
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && phase === 'playing') { event.preventDefault(); pauseGame(); }
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden && phase === 'playing') pauseGame();
});
window.addEventListener('pagehide', () => toMenu());
settingsHint();
refreshProfiles();

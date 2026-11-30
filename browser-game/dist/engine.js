// Physics uses a 720-unit-high playfield and seconds, independently of display refresh.
const HEIGHT = 720;
const modes = {
  Easy:   { lives: 5, bomb: .06, launch: [12,17], interval: [100,55] },
  Medium: { lives: 3, bomb: .10, launch: [14,20], interval: [90,40] },
  Hard:   { lives: 2, bomb: .15, launch: [16,24], interval: [75,28] },
  Zen:    { lives: 0, bomb: 0, launch: [16,26], interval: [45,18] }
};

// Peel, flesh, shadow and radius. Each fruit has a separate silhouette or skin pattern.
const fruit = {
  watermelon: ['#75c94b','#ff4f62','#155b3b',50],
  orange: ['#ffc344','#ff932c','#c24b12',44],
  apple: ['#ff5862','#ffdf96','#992238',44],
  lemon: ['#fff780','#ffe768','#d5971a',38],
  strawberry: ['#ff535a','#ff8790','#b82139',40],
  pineapple: ['#ffd65f','#fff2a1','#bf7219',46],
  coconut: ['#a37b58','#fff8d9','#4a302b',48],
  peach: ['#ffb989','#ffd28f','#d65a65',43],
  kiwi: ['#ba9665','#9ae44a','#765234',38],
  grape: ['#be80ee','#daacff','#6d398f',32]
};
const names = Object.keys(fruit);
const tau = Math.PI * 2;
const random = (low, high) => low + Math.random() * (high - low);
const spriteCache = new Map();

function oval(c,x,y,rx,ry,angle=0) {
  c.beginPath();
  c.ellipse(x,y,rx,ry,angle,0,tau);
}

function outline(c,name) {
  c.beginPath();
  if (name === 'strawberry') {
    c.moveTo(0,43);
    c.bezierCurveTo(-15,41,-39,7,-38,-14);
    c.bezierCurveTo(-38,-39,-16,-42,0,-32);
    c.bezierCurveTo(22,-43,39,-34,38,-12);
    c.bezierCurveTo(36,10,14,39,0,43);
  } else if (name === 'apple' || name === 'peach') {
    c.moveTo(0,-30);
    c.bezierCurveTo(-43,-53,-54,-4,-32,28);
    c.bezierCurveTo(-22,46,-10,44,0,39);
    c.bezierCurveTo(16,49,33,38,40,13);
    c.bezierCurveTo(54,-27,29,-49,0,-30);
  } else if (name === 'lemon') {
    c.moveTo(-48,1);
    c.bezierCurveTo(-42,-4,-29,-41,2,-36);
    c.bezierCurveTo(27,-36,37,-18,48,-3);
    c.bezierCurveTo(43,8,22,39,-5,36);
    c.bezierCurveTo(-31,35,-40,7,-48,1);
  } else {
    const narrow = ['kiwi','pineapple','grape'].includes(name);
    c.ellipse(0,0,narrow ? 35 : 43,42,0,0,tau);
  }
  c.closePath();
}

function leaf(c,x,y,angle,length) {
  c.save();
  c.translate(x,y);
  c.rotate(angle);
  c.beginPath();
  c.moveTo(0,0);
  c.quadraticCurveTo(length*.36,-13,length,-4);
  c.quadraticCurveTo(length*.55,9,0,0);
  c.fillStyle = '#589c47';
  c.fill();
  c.restore();
}

function makeSprite(name,side) {
  const key = name + side;
  if (spriteCache.has(key)) return spriteCache.get(key);
  const buffer = document.createElement('canvas');
  buffer.width = buffer.height = 168;
  const c = buffer.getContext('2d');
  c.translate(84,84);
  c.scale(1.5,1.5);
  const [peel,flesh,shadow] = fruit[name];
  const paint = c.createLinearGradient(-27,-38,29,43);
  paint.addColorStop(0,peel);
  paint.addColorStop(1,shadow);
  c.save();
  if (side) {
    c.beginPath();
    c.rect(side < 0 ? -54 : 0,-55,54,110);
    c.clip();
  }
  outline(c,name);
  c.fillStyle = paint;
  c.fill();
  c.strokeStyle = shadow;
  c.lineWidth = 2;
  c.stroke();
  c.clip();
  if (side) {
    c.scale(.87,.87);
    outline(c,name);
    c.fillStyle = flesh;
    c.fill();
    if (['orange','lemon'].includes(name)) {
      c.strokeStyle = '#fff6b2';
      for (let i=0;i<10;i++) {
        c.beginPath();
        c.moveTo(0,0);
        c.lineTo(Math.cos(i*tau/10)*40,Math.sin(i*tau/10)*40);
        c.stroke();
      }
    } else if (name === 'peach') {
      oval(c,0,0,12,17,.15);
      c.fillStyle = '#b57450';
      c.fill();
    } else if (['watermelon','kiwi','apple','grape'].includes(name)) {
      const count = name === 'kiwi' ? 24 : 10;
      for (let i=0;i<count;i++) {
        const a = i*tau/count;
        oval(c,Math.cos(a)*22,Math.sin(a)*25,1.6,3.4,a-Math.PI/2);
        c.fillStyle = '#422e32';
        c.fill();
      }
    }
  } else {
    c.strokeStyle = shadow;
    if (name === 'watermelon') {
      c.lineWidth = 6;
      for (const x of [-32,-12,10,31]) {
        c.beginPath();
        c.moveTo(x*.55,-43);
        c.bezierCurveTo(x*1.5,-20,x*.85,22,x*.65,44);
        c.stroke();
      }
    } else if (name === 'pineapple') {
      c.lineWidth = 1.7;
      for (let i=-90;i<90;i+=16) {
        c.beginPath();
        c.moveTo(i,-47); c.lineTo(i+91,47);
        c.moveTo(i,47); c.lineTo(i+91,-47); c.stroke();
      }
    } else if (['kiwi','orange','coconut','strawberry'].includes(name)) {
      for (let i=0;i<58;i++) {
        const a = i*2.4, r = Math.sqrt(i/58)*41;
        oval(c,Math.cos(a)*r,Math.sin(a)*r,1.1,name==='strawberry'?2.4:1.3,a);
        c.fillStyle = name==='strawberry'?'#ffe397':'rgba(80,40,22,.26)';
        c.fill();
      }
    } else if (name === 'peach') {
      c.beginPath();
      c.moveTo(-4,-26); c.quadraticCurveTo(15,1,3,31); c.stroke();
    }
    oval(c,-15,-21,10,4,-.55);
    c.fillStyle = 'rgba(255,255,255,.5)';
    c.fill();
  }
  c.restore();
  if (!side && ['orange','apple','grape','peach'].includes(name)) {
    leaf(c,0,-32,-.44,30);
    c.beginPath(); c.moveTo(0,-30); c.quadraticCurveTo(-2,-39,5,-47);
    c.strokeStyle = '#73502a'; c.lineWidth = 3; c.stroke();
  } else if (!side && ['strawberry','pineapple'].includes(name)) {
    for (const dir of [-2.85,-2.16,-1.6,-1.02,-.3]) {
      leaf(c,0,-30,dir,name==='pineapple'?25:20);
    }
  }
  spriteCache.set(key,buffer);
  return buffer;
}

function drawBomb(c,r) {
  c.save(); c.scale(r/40,r/40);
  const shade = c.createLinearGradient(-22,-34,22,34);
  shade.addColorStop(0,'#67667c'); shade.addColorStop(1,'#171629');
  oval(c,0,0,38,38); c.fillStyle = shade; c.fill();
  c.strokeStyle = '#f49377'; c.lineWidth = 2; c.stroke();
  c.fillStyle = '#47445c'; c.fillRect(-8,-45,16,11);
  c.beginPath(); c.moveTo(0,-45); c.quadraticCurveTo(9,-59,19,-48);
  c.strokeStyle = '#f1c193'; c.lineWidth = 3; c.stroke();
  oval(c,19,-48,4,4); c.fillStyle = '#ffde69'; c.fill();
  c.beginPath(); c.moveTo(-10,-10); c.lineTo(10,10);
  c.moveTo(10,-10); c.lineTo(-10,10);
  c.strokeStyle = '#ffe6c5'; c.lineWidth = 5; c.lineCap = 'round'; c.stroke();
  c.restore();
}

export class Game {
  constructor(canvas,onHud,onEnd) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.onHud = onHud;
    this.onEnd = onEnd;
    this.active = false;
    this.width = 1280;
  }

  start(mode) {
    this.mode = modes[mode] ? mode : 'Easy';
    this.config = modes[this.mode];
    this.active = true;
    this.score = this.streak = this.bestStreak = this.combo = 0;
    this.lives = this.config.lives;
    this.elapsed = this.flash = this.comboUntil = 0;
    this.nextSpawn = .3;
    this.lastTime = null;
    this.objects = []; this.effects = []; this.labels = []; this.trail = [];
    this.previous = null;
    this.resize();
    this.emit();
  }

  stop() {
    this.active = false;
    this.ctx.setTransform(1,0,0,1,0,0);
    this.ctx.clearRect(0,0,this.canvas.width,this.canvas.height);
  }

  resumeClock() {
    this.lastTime = null;
    this.previous = null;
    this.trail.length = 0;
  }

  status() {
    return {score:this.score, lives:this.lives, time:Math.max(0,Math.ceil(60-this.elapsed)),
      bestStreak:this.bestStreak, combo:this.combo};
  }

  emit() {
    this.onHud(this.status());
  }

  finish() {
    this.active = false;
    this.onEnd(this.status());
  }

  resize() {
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const width = HEIGHT * rect.width/rect.height;
    const dpr = Math.min(window.devicePixelRatio || 1,2);
    const pixelsX = Math.round(rect.width*dpr), pixelsY = Math.round(rect.height*dpr);
    if (this.canvas.width !== pixelsX || this.canvas.height !== pixelsY || this.width !== width) {
      const ratio = width/this.width;
      const sizeRatio = Math.min(1,width/550)/Math.min(1,this.width/550);
      for (const obj of this.objects) {
        obj.x *= ratio;
        obj.vx *= ratio;
        obj.r *= sizeRatio;
      }
      for (const obj of [...this.effects,...this.labels,...this.trail]) obj.x *= ratio;
      this.previous = null;
      this.canvas.width = pixelsX; this.canvas.height = pixelsY;
      this.width = width;
    }
    this.ctx.setTransform(this.canvas.width/this.width,0,0,this.canvas.height/HEIGHT,0,0);
  }

  spawn() {
    const zen = this.mode==='Zen';
    const count = Math.min((zen?22:12)-this.objects.length, Math.floor(random(zen?2:1,zen?6:4)));
    for (let i=0;i<count;i++) {
      const name = names[Math.floor(random(0,names.length))];
      const bomb = Math.random()<this.config.bomb;
      const r = (bomb?40:fruit[name][3])*Math.min(1,this.width/550);
      const x = random(r,this.width-r);
      const speed = random(...this.config.launch)*60;
      const apexSpeed = Math.min(speed*random(.78,1),1100);
      // Aim across the field on phones so narrow screens still get a playable arc.
      const target = random(r,this.width-r);
      this.objects.push({name,bomb,r,x,y:HEIGHT+r,vx:(target-x)/(2*apexSpeed/1008),
        vy:-apexSpeed,spin:random(-3,3),angle:random(-.8,.8)});
    }
    const [base,min] = this.config.interval;
    this.nextSpawn = this.elapsed + Math.max(min,base-this.elapsed*.5)/60;
  }

  setPoint(nx,ny) {
    if (!this.active) return;
    if (!Number.isFinite(nx) || !Number.isFinite(ny)) {
      this.previous = null;
      return;
    }
    const point = {x:nx*this.width,y:ny*HEIGHT,t:this.elapsed};
    const old = this.previous;
    if (!old || this.elapsed-old.t > .22) {
      this.previous = point;
      this.trail.push({...point,start:true});
      return;
    }
    const dx=point.x-old.x, dy=point.y-old.y, length=dx*dx+dy*dy;
    if (length < 16) return;
    this.previous = point;
    this.trail.push(point);
    let hits = 0;
    this.objects = this.objects.filter(obj=>{
      const along = Math.max(0,Math.min(1,((obj.x-old.x)*dx+(obj.y-old.y)*dy)/length));
      const distance = Math.hypot(obj.x-old.x-along*dx,obj.y-old.y-along*dy);
      if (distance>obj.r+5) return true;
      if (obj.bomb) {
        this.loseLife();
        this.combo = 0;
        this.label(obj,'BOMB','#ffb59e');
      } else {
        hits++;
        this.burst(obj,Math.atan2(dy,dx));
      }
      return false;
    });
    if (hits) {
      this.combo += hits;
      this.comboUntil = this.elapsed+70/60;
      this.streak += hits;
      this.bestStreak = Math.max(this.bestStreak,this.streak);
      const bonus = hits*(this.combo>3?3:hits>1?2:1);
      this.score += bonus;
      this.label(point,this.combo>1?'COMBO ×'+this.combo+'  +'+bonus:'+'+bonus,'#fff4bc');
    }
    if (hits || this.flash>0) this.emit();
    if (this.mode!=='Zen' && this.lives<=0) this.finish();
  }

  loseLife() {
    this.lives = Math.max(0,this.lives-1);
    this.streak = 0;
    this.flash = .2;
  }

  label(point,text,color) {
    this.labels.push({x:point.x,y:point.y-24,text,color,life:.8});
  }

  burst(obj,angle) {
    for (const side of [-1,1]) {
      this.effects.push({...obj,side,vx:side*random(130,270),vy:random(-310,-145),
        angle:angle+Math.PI/2,spin:side*random(1,4),life:.76,maxLife:.76});
    }
    for (let i=0;i<17;i++) {
      const speed = random(55,380), a = random(0,tau);
      this.effects.push({x:obj.x,y:obj.y,vx:Math.cos(a)*speed,vy:Math.sin(a)*speed-60,
        r:random(2,6),color:i%4?fruit[obj.name][1]:fruit[obj.name][0],life:.54,maxLife:.54});
    }
    for (let i=0;i<7;i++) {
      this.effects.push({x:obj.x+random(-24,24),y:obj.y+random(-15,15),vx:0,vy:0,
        splat:true,r:random(2,12),color:fruit[obj.name][1],life:1.2,maxLife:1.2});
    }
  }

  tick(time) {
    if (!this.active) return;
    this.resize();
    const dt = this.lastTime===null ? 0 : Math.max(0,(time-this.lastTime)/1000);
    this.lastTime = time;
    const previousSecond = Math.floor(this.elapsed);
    this.elapsed += dt;
    if (this.mode==='Zen' && this.elapsed>=60) {
      this.emit(); this.finish(); return;
    }
    let changed = this.mode==='Zen' && previousSecond!==Math.floor(this.elapsed);
    if (this.combo && this.elapsed>=this.comboUntil) {
      this.combo = 0; changed = true;
    }
    if (this.elapsed>=this.nextSpawn) this.spawn();
    const step = Math.min(dt,.05);
    for (const obj of this.objects) {
      obj.vy+=1008*step; obj.x+=obj.vx*step; obj.y+=obj.vy*step; obj.angle+=obj.spin*step;
    }
    this.objects = this.objects.filter(obj=>{
      if (obj.y<=HEIGHT+120) return obj.x>=-120 && obj.x<=this.width+120;
      if (!obj.bomb && this.mode!=='Zen') {
        this.loseLife(); changed = true;
      }
      return false;
    });
    for (const e of this.effects) {
      e.life-=dt;
      if (!e.splat) {
        e.vy+=790*step; e.x+=e.vx*step; e.y+=e.vy*step;
        if (e.side) e.angle+=e.spin*step;
      }
    }
    for (const label of this.labels) { label.life-=dt; label.y-=45*step; }
    this.effects=this.effects.filter(e=>e.life>0);
    this.labels=this.labels.filter(p=>p.life>0);
    this.trail=this.trail.filter(p=>this.elapsed-p.t<.20);
    this.flash=Math.max(0,this.flash-dt);
    this.draw();
    if (changed) this.emit();
    if (this.mode!=='Zen' && this.lives<=0) this.finish();
  }

  drawObject(c,obj) {
    c.save(); c.translate(obj.x,obj.y); c.rotate(obj.angle);
    if (obj.bomb) drawBomb(c,obj.r);
    else {
      const size=obj.r*2.6;
      c.drawImage(makeSprite(obj.name,obj.side||0),-size/2,-size/2,size,size);
    }
    c.restore();
  }

  draw() {
    const c = this.ctx;
    c.clearRect(0,0,this.width,HEIGHT);
    for (const e of this.effects) {
      c.globalAlpha = Math.min(1,e.life/e.maxLife*2)*(e.splat?.33:1);
      if (e.side) this.drawObject(c,e);
      else {
        oval(c,e.x,e.y,e.r,e.r*(e.splat?.65:1));
        c.fillStyle=e.color; c.fill();
      }
    }
    c.globalAlpha=1;
    for (const obj of this.objects) this.drawObject(c,obj);
    c.lineCap='round';
    for (let i=1;i<this.trail.length;i++) {
      const a=this.trail[i-1], b=this.trail[i];
      if (b.start) continue;
      const opacity=Math.max(0,1-(this.elapsed-b.t)/.2);
      c.globalAlpha=opacity*.75;
      c.beginPath(); c.moveTo(a.x,a.y); c.lineTo(b.x,b.y);
      c.strokeStyle='#ffac42'; c.lineWidth=9*opacity+.6; c.stroke();
      c.strokeStyle='#fffbe2'; c.lineWidth=3.8*opacity+.5; c.stroke();
    }
    if (this.trail.length) {
      const head=this.trail[this.trail.length-1];
      c.globalAlpha=Math.max(0,1-(this.elapsed-head.t)/.2);
      oval(c,head.x,head.y,4.8,4.8); c.fillStyle='#fff9d9'; c.fill();
    }
    c.textAlign='center'; c.font='bold 26px system-ui, sans-serif'; c.lineJoin='round';
    for (const p of this.labels) {
      c.globalAlpha=Math.min(1,p.life*3);
      const half=c.measureText(p.text).width/2+4;
      const x=Math.max(half,Math.min(this.width-half,p.x));
      c.lineWidth=4; c.strokeStyle='#48252d'; c.strokeText(p.text,x,p.y);
      c.fillStyle=p.color; c.fillText(p.text,x,p.y);
    }
    c.globalAlpha=1;
    if (this.flash>0) {
      c.fillStyle='rgba(255,74,52,'+this.flash+')'; c.fillRect(0,0,this.width,HEIGHT);
    }
  }
}

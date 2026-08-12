"""
FRUIT NINJA CAM — Samurai Edition
pip install opencv-python mediapipe numpy pillow
W/S or arrows = navigate  |  Enter = select
Swipe index finger = slice  |  Q = back  |  R = restart
"""

import cv2, mediapipe as mp, numpy as np
import random, math, time, urllib.request, os, json, threading
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
from mediapipe.tasks.python.vision import HandLandmarkerOptions, RunningMode
from PIL import Image, ImageDraw, ImageFont

# ══════════════════════════════════════════════════════════════════════════════
WIN_W, WIN_H = 1280, 720
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH   = os.path.join(SCRIPT_DIR, "hand_landmarker.task")
DATA_PATH    = os.path.join(SCRIPT_DIR, "fn_data.json")
FONT_DIR     = os.path.join(SCRIPT_DIR, "fn_fonts")
os.makedirs(FONT_DIR, exist_ok=True)

# ══════════════════════════════════════════════════════════════════════════════
#  MEDIAPIPE  — V1 style, at module level, no threads
# ══════════════════════════════════════════════════════════════════════════════
def _ensure_model():
    if not os.path.exists(MODEL_PATH) or os.path.getsize(MODEL_PATH) < 1000000:
        print("Downloading hand model (~29MB)…")
        urllib.request.urlretrieve(
            "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
            "hand_landmarker/float16/1/hand_landmarker.task", MODEL_PATH)
        print("Done.")

_ensure_model()

_finger_pos_global = None
_EMA = 0.5   # smoothing: 0=frozen, 1=raw. 0.5 = balanced smooth+responsive

def _result_callback(result, output_image, timestamp_ms):
    global _finger_pos_global
    if result.hand_landmarks:
        lm  = result.hand_landmarks[0][8]
        raw = (int((1 - lm.x) * WIN_W), int(lm.y * WIN_H))
        if _finger_pos_global is None:
            _finger_pos_global = raw
        else:
            _finger_pos_global = (
                int(_finger_pos_global[0]*(1-_EMA) + raw[0]*_EMA),
                int(_finger_pos_global[1]*(1-_EMA) + raw[1]*_EMA),
            )
    else:
        _finger_pos_global = None

hand_detector = mp_vision.HandLandmarker.create_from_options(
    HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=RunningMode.LIVE_STREAM,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6,
        result_callback=_result_callback,
    )
)

# ══════════════════════════════════════════════════════════════════════════════
#  DATA
# ══════════════════════════════════════════════════════════════════════════════
def load_data():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH) as f:
            return json.load(f)
    return {"profiles": {}}

def save_data(data):
    with open(DATA_PATH, "w") as f:
        json.dump(data, f, indent=2)

# ══════════════════════════════════════════════════════════════════════════════
#  FONTS
# ══════════════════════════════════════════════════════════════════════════════
FONT_URLS = {
    "Zen_Antique.ttf":
        "https://fonts.gstatic.com/s/zenantique/v11/AYCPpXPpYAHLHngo-Gzy8R72pFQ.ttf",
    "Shippori_Mincho.ttf":
        "https://fonts.gstatic.com/s/shipporimincho/v18/VdGGAZweH5EbgHY6YExcZfDoj0BA2_-C7LoS7g.ttf",
    "Sawarabi_Mincho.ttf":
        "https://fonts.gstatic.com/s/sawarabimincho/v17/8QIRdiDOrfiq0b7R8O1Iw9WLcY5TLahP46UDUw.ttf",
}
_font_cache = {}

def _dl_font(name):
    path = os.path.join(FONT_DIR, name)
    if not os.path.exists(path) or os.path.getsize(path) < 1000:
        try: urllib.request.urlretrieve(FONT_URLS[name], path)
        except: pass
    return path

def get_font(name, size):
    key = (name, size)
    if key in _font_cache: return _font_cache[key]
    path = _dl_font(name)
    font = None
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        try: font = ImageFont.truetype(path, size)
        except: pass
    if font is None:
        for wf in [r"C:\Windows\Fonts\impact.ttf",
                   r"C:\Windows\Fonts\arialbd.ttf",
                   r"C:\Windows\Fonts\arial.ttf"]:
            if os.path.exists(wf):
                try: font = ImageFont.truetype(wf, size); break
                except: pass
    if font is None: font = ImageFont.load_default()
    _font_cache[key] = font
    return font

def _measure_text(text, font):
    tmp = Image.new("RGBA", (1,1))
    bb  = ImageDraw.Draw(tmp).textbbox((0,0), text, font=font)
    return bb[2]-bb[0], bb[3]-bb[1]

def _measure_text_full(text, font):
    """Returns (tw, th, top_offset) — top_offset is the gap above visual text."""
    tmp = Image.new("RGBA", (1,1))
    bb  = ImageDraw.Draw(tmp).textbbox((0,0), text, font=font)
    return bb[2]-bb[0], bb[3]-bb[1], bb[1]

# Patch cache — each unique (text, font, color, shadow) renders once, blitted forever
_patch_cache = {}

def _render_patch(text, font, color, shadow):
    """Render text to a tiny BGRA numpy array. Cached."""
    key = (text, id(font), color, shadow)
    if key in _patch_cache:
        return _patch_cache[key]
    tw, th = _measure_text(text, font)
    if tw < 1 or th < 1:
        _patch_cache[key] = None
        return None
    pad  = 4
    surf = Image.new("RGBA", (tw+pad*2+4, th+pad*2+4), (0,0,0,0))
    drw  = ImageDraw.Draw(surf)
    if shadow:
        for dx,dy in [(2,2),(3,3)]:
            drw.text((pad+dx,pad+dy), text, font=font, fill=(0,0,0,180))
    drw.text((pad,pad), text, font=font, fill=(color[2],color[1],color[0],255))
    arr  = np.array(surf, dtype=np.uint8)
    _patch_cache[key] = (arr, pad)
    return _patch_cache[key]

def _blit_patch(frame, patch_data, x, y, anchor="lt", opacity=1.0):
    if patch_data is None: return
    arr, pad = patch_data
    h, w = arr.shape[:2]
    vis_w = w - pad*2 - 4
    vis_h = h - pad*2 - 4
    if anchor == "mt": x -= vis_w // 2
    elif anchor == "rt": x -= vis_w
    elif anchor == "mc":  # center both axes
        x -= vis_w // 2
        y -= vis_h // 2
    px = x - pad; py = y - pad
    fx0=max(0,px); fy0=max(0,py)
    fx1=min(WIN_W,px+w); fy1=min(WIN_H,py+h)
    if fx1<=fx0 or fy1<=fy0: return
    sx0=fx0-px; sy0=fy0-py
    patch = arr[sy0:sy0+(fy1-fy0), sx0:sx0+(fx1-fx0)]
    a_ch  = (patch[:,:,3:4].astype(np.float32)/255.0) * opacity
    rgb   = patch[:,:,:3][:,:,::-1]
    roi   = frame[fy0:fy1,fx0:fx1].astype(np.float32)
    frame[fy0:fy1,fx0:fx1] = np.clip(
        roi*(1-a_ch)+rgb.astype(np.float32)*a_ch, 0,255).astype(np.uint8)

def pil_text(frame, text, pos, font, color=(255,255,255),
             shadow=True, anchor="lt", opacity=1.0):
    patch = _render_patch(text, font, color, shadow)
    _blit_patch(frame, patch, pos[0], pos[1], anchor, opacity)

_glow_cache = {}

def pil_text_glow(frame, text, pos, font, color, glow_color, anchor="lt"):
    key = (text, id(font), color, glow_color)
    if key not in _glow_cache:
        tw, th = _measure_text(text, font)
        pad = 18
        surf = Image.new("RGBA",(tw+pad*2,th+pad*2),(0,0,0,0))
        drw  = ImageDraw.Draw(surf)
        gc   = (glow_color[2],glow_color[1],glow_color[0],150)
        for off in range(10,0,-2):
            for dx,dy in [(off,off),(-off,off),(off,-off),(-off,-off)]:
                drw.text((pad+dx,pad+dy),text,font=font,fill=gc)
        drw.text((pad+2,pad+2),text,font=font,fill=(0,0,0,200))
        drw.text((pad,pad),text,font=font,fill=(color[2],color[1],color[0],255))
        _glow_cache[key] = (np.array(surf, dtype=np.uint8), pad, tw)
    arr, pad, tw = _glow_cache[key]
    h, w = arr.shape[:2]
    x, y = pos
    if anchor=="mt": x -= tw//2
    px=x-pad; py=y-pad
    fx0=max(0,px); fy0=max(0,py)
    fx1=min(WIN_W,px+w); fy1=min(WIN_H,py+h)
    if fx1<=fx0 or fy1<=fy0: return
    sx0=fx0-px; sy0=fy0-py
    patch = arr[sy0:sy0+(fy1-fy0), sx0:sx0+(fx1-fx0)]
    a_ch  = patch[:,:,3:4].astype(np.float32)/255.0
    rgb   = patch[:,:,:3][:,:,::-1]
    roi   = frame[fy0:fy1,fx0:fx1].astype(np.float32)
    frame[fy0:fy1,fx0:fx1] = np.clip(
        roi*(1-a_ch)+rgb.astype(np.float32)*a_ch, 0,255).astype(np.uint8)

# ══════════════════════════════════════════════════════════════════════════════
#  PRIMITIVES
# ══════════════════════════════════════════════════════════════════════════════
def cc(frame, cx, cy, r, color, t=-1):
    cv2.circle(frame,(int(cx),int(cy)),max(1,int(r)),color,t,cv2.LINE_AA)

def draw_rounded_rect(frame, x,y,w,h,r,color,alpha=0.7):
    ov=frame.copy()
    cv2.rectangle(ov,(x+r,y),(x+w-r,y+h),color,-1)
    cv2.rectangle(ov,(x,y+r),(x+w,y+h-r),color,-1)
    for cx2,cy2 in [(x+r,y+r),(x+w-r,y+r),(x+r,y+h-r),(x+w-r,y+h-r)]:
        cv2.circle(ov,(cx2,cy2),r,color,-1)
    cv2.addWeighted(ov,alpha,frame,1-alpha,0,frame)

def draw_heart(frame,cx,cy,size,color,empty=False):
    pts=[]
    for i in range(100):
        t=2*math.pi*i/100
        hx=size*16*math.sin(t)**3
        hy=-size*(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))
        pts.append([int(cx+hx),int(cy+hy)])
    arr=np.array([pts],dtype=np.int32)
    if empty: cv2.polylines(frame,arr,True,(60,60,80),2,cv2.LINE_AA)
    else:
        cv2.fillPoly(frame,arr,color,cv2.LINE_AA)
        cc(frame,cx-size*4,cy-size*4,max(1,int(size*2)),(220,180,200))

def draw_lives(frame,lives,max_lives):
    gap=52; sx=WIN_W-gap*max_lives-15
    for i in range(max_lives):
        cx=sx+i*gap+24
        if i<lives: draw_heart(frame,cx,35,1.2,(30,30,180))
        else:        draw_heart(frame,cx,35,1.2,(60,60,80),empty=True)

# ══════════════════════════════════════════════════════════════════════════════
#  MOUSE TRACKING  (for petal wind)
# ══════════════════════════════════════════════════════════════════════════════
_mouse_x, _mouse_y   = WIN_W//2, WIN_H//2
_mouse_vx, _mouse_vy = 0.0, 0.0
_prev_mx,  _prev_my  = WIN_W//2, WIN_H//2

def _mouse_callback(event, x, y, flags, param):
    global _mouse_x, _mouse_y
    _mouse_x, _mouse_y = x, y

def update_mouse_velocity():
    global _mouse_vx, _mouse_vy, _prev_mx, _prev_my
    _mouse_vx = (_mouse_x - _prev_mx) * 0.6
    _mouse_vy = (_mouse_y - _prev_my) * 0.6
    _prev_mx, _prev_my = _mouse_x, _mouse_y

# ══════════════════════════════════════════════════════════════════════════════
#  CHERRY BLOSSOM PETALS  — with wind physics
# ══════════════════════════════════════════════════════════════════════════════
class Petal:
    def __init__(self, y_start=None):
        self.reset(y_start)

    def reset(self, y_start=None):
        self.x      = random.uniform(0, WIN_W)
        self.y      = y_start if y_start is not None else random.uniform(-WIN_H, 0)
        self.size   = random.uniform(4, 11)
        self.base_spd  = random.uniform(1.2, 3.0)
        self.base_drift= random.uniform(-0.7, 0.7)
        self.spd    = self.base_spd
        self.drift  = self.base_drift
        self.rot    = random.uniform(0, 360)
        self.rot_spd= random.uniform(-2, 2)
        self.wind_vx= 0.0
        self.wind_vy= 0.0
        self.color  = (
            random.randint(170,230),
            random.randint(150,200),
            random.randint(195,255),
        )

    def update(self, mouse_vx=0, mouse_vy=0, mx=WIN_W//2, my=WIN_H//2):
        dx   = self.x - mx
        dy   = self.y - my
        dist = max(1, math.hypot(dx, dy))
        wind_strength = max(0, 1.0 - dist/320)

        speed = math.hypot(mouse_vx, mouse_vy)
        if speed > 4:
            self.wind_vx += mouse_vx * wind_strength * 0.18
            self.wind_vy += mouse_vy * wind_strength * 0.12

        self.wind_vx *= 0.88
        self.wind_vy *= 0.88

        self.x   += self.drift + self.wind_vx + math.sin(self.y*0.02)*0.4
        self.y   += self.base_spd + max(0, self.wind_vy)
        self.rot += self.rot_spd + abs(self.wind_vx)*0.3

        if self.y > WIN_H + 20: self.reset()
        if self.x < -20:        self.x = WIN_W + 10
        if self.x > WIN_W + 20: self.x = -10

    def draw(self, frame):
        cx, cy = int(self.x), int(self.y)
        if 0<=cx<WIN_W and 0<=cy<WIN_H:
            cv2.ellipse(frame,(cx,cy),
                        (int(self.size),int(self.size*0.55)),
                        self.rot,0,360,self.color,-1,cv2.LINE_AA)

PETALS = [Petal(random.uniform(0,WIN_H)) for _ in range(80)]

# ══════════════════════════════════════════════════════════════════════════════
#  GAME CONSTANTS
# ══════════════════════════════════════════════════════════════════════════════
GRAVITY            = 0.28
TRAIL_LEN          = 20
SLICE_TRAIL_FRAMES = 14
MAX_PROJECTILES    = 12

MODE_CATEGORIES = ["Classic", "Zen"]

CLASSIC_DIFFICULTIES = {
    "Easy":   {"lives":5,"bomb_chance":0.06,"speed_min":12,"speed_max":17,
               "spawn_base":100,"spawn_min":55,"timed":False,"display":"Easy"},
    "Medium": {"lives":3,"bomb_chance":0.10,"speed_min":14,"speed_max":20,
               "spawn_base":90,"spawn_min":40,"timed":False,"display":"Medium"},
    "Hard":   {"lives":2,"bomb_chance":0.15,"speed_min":16,"speed_max":24,
               "spawn_base":75,"spawn_min":28,"timed":False,"display":"Hard"},
}

MODES = {
    "Easy":   CLASSIC_DIFFICULTIES["Easy"],
    "Medium": CLASSIC_DIFFICULTIES["Medium"],
    "Hard":   CLASSIC_DIFFICULTIES["Hard"],
    "Zen":    {"lives":99,"bomb_chance":0.0,"speed_min":16,"speed_max":26,
               "spawn_base":45,"spawn_min":18,"timed":True,"duration":60,"display":"Zen"},
}

# ══════════════════════════════════════════════════════════════════════════════
#  FRUITS
# ══════════════════════════════════════════════════════════════════════════════
FRUITS = {
    "watermelon": {"outer":(25,115,25),  "inner":(45,45,205),  "seed":(8,8,8),
                   "shape":"round",   "points":1,"radius":50,"stripe":(15,80,15)},
    "orange":     {"outer":(0,125,255),  "inner":(0,165,255),  "seed":(28,28,18),
                   "shape":"round",   "points":1,"radius":44,"stripe":None},
    "apple":      {"outer":(0,0,195),    "inner":(25,55,235),  "seed":(12,12,8),
                   "shape":"apple",   "points":1,"radius":44,"stripe":None},
    "lemon":      {"outer":(0,205,250),  "inner":(0,232,255),  "seed":(18,18,8),
                   "shape":"oval",    "points":2,"radius":38,"stripe":None},
    "strawberry": {"outer":(25,25,195),  "inner":(55,70,225),  "seed":(195,195,255),
                   "shape":"strawberry","points":2,"radius":40,"stripe":None},
    "pineapple":  {"outer":(0,175,250),  "inner":(0,218,255),  "seed":(0,95,175),
                   "shape":"round",   "points":2,"radius":46,"stripe":(0,135,195)},
    "coconut":    {"outer":(38,55,75),   "inner":(215,228,238),"seed":(58,78,98),
                   "shape":"round",   "points":3,"radius":48,"stripe":(28,42,58)},
    "peach":      {"outer":(95,155,250), "inner":(115,185,255),"seed":(18,28,98),
                   "shape":"round",   "points":2,"radius":43,"stripe":None},
    "kiwi":       {"outer":(28,95,55),   "inner":(55,195,72),  "seed":(8,18,8),
                   "shape":"oval",    "points":2,"radius":38,"stripe":(18,68,38)},
    "grape":      {"outer":(135,32,135), "inner":(175,72,175), "seed":(72,16,72),
                   "shape":"round",   "points":1,"radius":32,"stripe":None},
}
FRUIT_NAMES = list(FRUITS.keys())

# ══════════════════════════════════════════════════════════════════════════════
#  PRE-ROTATED SPRITE CACHE
# ══════════════════════════════════════════════════════════════════════════════
ANGLE_STEP  = 5
ANGLE_COUNT = 360 // ANGLE_STEP
_sprite_cache = {}
_half_cache   = {}

def _render_fruit_to_bgra(name):
    info = FRUITS[name]
    r    = info["radius"]
    sz   = r*2 + 24
    img  = np.zeros((sz, sz, 4), dtype=np.uint8)
    cx = cy = r + 12

    def _cc(x,y,rad,col):
        cv2.circle(img,(x,y),max(1,rad),(*col,255),-1,cv2.LINE_AA)

    shape = info["shape"]
    if shape in ("oval","strawberry"):
        rx,ry = int(r*0.75), r
        cv2.ellipse(img,(cx,cy),(rx,ry),0,0,360,(*info["outer"],255),-1,cv2.LINE_AA)
        cv2.ellipse(img,(cx-rx//5,cy-ry//5),(rx//2,ry//2),0,0,360,
                    (*info["inner"],255),-1,cv2.LINE_AA)
        if shape=="strawberry":
            for i in range(8):
                a2=i*45; sx2=int(cx+rx*0.5*math.cos(math.radians(a2)))
                sy2=int(cy+ry*0.5*math.sin(math.radians(a2)))
                _cc(sx2,sy2,3,info["seed"])
            pts=np.array([[cx-8,cy-ry],[cx,cy-ry-12],[cx+8,cy-ry]],np.int32)
            cv2.fillPoly(img,[pts],(30,130,30,255),cv2.LINE_AA)
    else:
        outer = info["outer"]; inner2 = info["inner"]
        for i in range(r,0,-1):
            t   = i/r
            col = tuple(int(inner2[c]*(1-t)+outer[c]*t) for c in range(3))
            cv2.circle(img,(cx,cy),i,(*col,255),-1,cv2.LINE_AA)
        if info["stripe"]:
            sc = info["stripe"]
            for i in range(-2,3):
                sx2=cx+i*r//3
                cv2.line(img,(sx2,cy-r),(sx2,cy+r),(*sc,140),2,cv2.LINE_AA)
        if shape=="apple":
            cv2.circle(img,(cx,cy-r+4),r//4,(*info["outer"],255),-1,cv2.LINE_AA)
            pts=np.array([[cx,cy-r],[cx+14,cy-r-10],[cx+6,cy-r+2]],np.int32)
            cv2.fillPoly(img,[pts],(30,130,30,255),cv2.LINE_AA)
    _cc(cx-r//3,cy-r//3,max(3,r//5),(255,255,255))
    shadow = np.zeros_like(img)
    cv2.circle(shadow,(cx+5,cy+5),r,(0,0,0,60),-1,cv2.LINE_AA)
    sa = shadow[:,:,3:4].astype(np.float32)/255.0
    fa = img[:,:,3:4].astype(np.float32)/255.0
    combined_a = np.clip(sa*(1-fa)+fa,0,1)
    rgb_out    = np.clip(
        shadow[:,:,:3].astype(np.float32)*sa*(1-fa) +
        img[:,:,:3].astype(np.float32)*fa, 0,255).astype(np.uint8)
    result = np.zeros_like(img)
    result[:,:,:3] = rgb_out
    result[:,:,3]  = (combined_a[:,:,0]*255).astype(np.uint8)
    return result

def _render_half_to_bgra(name, side):
    info = FRUITS[name]
    r    = info["radius"]
    sz   = r*2+24
    img  = np.zeros((sz,sz,4),dtype=np.uint8)
    cx=cy= r+12
    outer=info["outer"]; inner2=info["inner"]; seed=info["seed"]
    for i in range(r,0,-1):
        t=i/r
        col=tuple(int(inner2[c]*(1-t)+outer[c]*t) for c in range(3))
        cv2.circle(img,(cx,cy),i,(*col,255),-1,cv2.LINE_AA)
    for i in range(r-4,0,-1):
        t=i/(r-4)
        flesh=tuple(min(255,int(inner2[c]*1.15*(1-t)+inner2[c]*t)) for c in range(3))
        cv2.circle(img,(cx,cy),i,(*flesh,255),-1,cv2.LINE_AA)
    for i in range(6):
        a2=math.radians(i*60+15)
        sx2=int(cx+(r*0.5)*math.cos(a2)); sy2=int(cy+(r*0.5)*math.sin(a2))
        cv2.circle(img,(sx2,sy2),4,(*seed,255),-1,cv2.LINE_AA)
    cv2.line(img,(cx,cy-r),(cx,cy+r),(255,255,255,120),2,cv2.LINE_AA)
    mask=np.zeros((sz,sz),dtype=np.uint8)
    if side=="left":
        cv2.rectangle(mask,(0,0),(cx,sz),255,-1)
    else:
        cv2.rectangle(mask,(cx,0),(sz,sz),255,-1)
    img[:,:,3] = np.minimum(img[:,:,3], mask)
    return img

def _rotate_bgra(arr, angle_deg):
    h,w = arr.shape[:2]
    M   = cv2.getRotationMatrix2D((w//2,h//2), -angle_deg, 1.0)
    rot = cv2.warpAffine(arr, M, (w,h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(0,0,0,0))
    return rot

def build_sprite_cache():
    for name in FRUIT_NAMES:
        base      = _render_fruit_to_bgra(name)
        lhalf     = _render_half_to_bgra(name,"left")
        rhalf     = _render_half_to_bgra(name,"right")
        for bucket in range(ANGLE_COUNT):
            angle = bucket * ANGLE_STEP
            _sprite_cache[(name,bucket)]        = _rotate_bgra(base,  angle)
            _half_cache[(name,"left",  bucket)] = _rotate_bgra(lhalf, angle)
            _half_cache[(name,"right", bucket)] = _rotate_bgra(rhalf, angle)

_sprites_ready = False
def _sprite_thread():
    global _sprites_ready
    build_sprite_cache()
    _sprites_ready = True

threading.Thread(target=_sprite_thread, daemon=True).start()

def _blit_bgra(frame, arr, cx, cy, alpha=1.0):
    h,w = arr.shape[:2]
    x0=int(cx-w//2); y0=int(cy-h//2)
    x1=x0+w;         y1=y0+h
    fx0=max(0,x0); fy0=max(0,y0)
    fx1=min(WIN_W,x1); fy1=min(WIN_H,y1)
    if fx1<=fx0 or fy1<=fy0: return
    sx0=fx0-x0; sy0=fy0-y0
    patch = arr[sy0:sy0+(fy1-fy0), sx0:sx0+(fx1-fx0)]
    a_ch  = (patch[:,:,3:4].astype(np.float32)/255.0)*alpha
    rgb   = patch[:,:,:3]
    roi   = frame[fy0:fy1,fx0:fx1].astype(np.float32)
    frame[fy0:fy1,fx0:fx1] = np.clip(
        roi*(1-a_ch)+rgb.astype(np.float32)*a_ch,0,255).astype(np.uint8)

def draw_fruit_sprite(frame, x, y, angle, name):
    if _sprites_ready:
        bucket = (int(angle) % 360) // ANGLE_STEP
        arr    = _sprite_cache.get((name, bucket))
        if arr is not None:
            _blit_bgra(frame, arr, x, y)
            return
    _draw_fruit_direct(frame, x, y, angle, name)

def draw_half_sprite(frame, x, y, angle, name, side, life):
    if _sprites_ready:
        bucket = (int(angle) % 360) // ANGLE_STEP
        arr    = _half_cache.get((name, side, bucket))
        if arr is not None:
            _blit_bgra(frame, arr, x, y, alpha=min(1.0, life/15))
            return
    _draw_fruit_direct(frame, x, y, angle, name)

def _draw_fruit_direct(frame, x, y, angle, name):
    info = FRUITS[name]
    r    = info["radius"]
    cx,cy= int(x),int(y)
    cc(frame,cx+5,cy+5,r,(0,0,0))
    shape=info["shape"]
    if shape in ("oval","strawberry"):
        rx,ry=int(r*0.75),r
        cv2.ellipse(frame,(cx,cy),(rx,ry),int(angle),0,360,info["outer"],-1,cv2.LINE_AA)
        cv2.ellipse(frame,(cx-rx//5,cy-ry//5),(rx//2,ry//2),int(angle),0,360,info["inner"],-1,cv2.LINE_AA)
        if shape=="strawberry":
            for i in range(8):
                a2=angle+i*45
                sx2=int(cx+rx*0.5*math.cos(math.radians(a2)))
                sy2=int(cy+ry*0.5*math.sin(math.radians(a2)))
                cc(frame,sx2,sy2,3,info["seed"])
            leaf=np.array([[cx-8,cy-ry],[cx,cy-ry-12],[cx+8,cy-ry]],np.int32)
            cv2.fillPoly(frame,[leaf],(30,120,30),cv2.LINE_AA)
    else:
        cc(frame,cx,cy,r,info["outer"])
        if info["stripe"]:
            for i in range(-2,3):
                sx2=cx+i*r//3
                cv2.line(frame,(sx2,cy-r),(sx2,cy+r),info["stripe"],2,cv2.LINE_AA)
        cc(frame,cx-r//5,cy-r//5,r//2,info["inner"])
        if shape=="apple":
            cc(frame,cx,cy-r+4,r//4,info["outer"])
            pts=np.array([[cx,cy-r],[cx+14,cy-r-10],[cx+6,cy-r+2]],np.int32)
            cv2.fillPoly(frame,[pts],(30,130,30),cv2.LINE_AA)
    cc(frame,cx-r//3,cy-r//3,max(3,r//5),(255,255,255))

def _draw_bomb(frame, x, y, r=40):
    cx,cy=int(x),int(y)
    cc(frame,cx+4,cy+4,r,(0,0,0))
    cc(frame,cx,cy,r,(22,22,22))
    cc(frame,cx-r//4,cy-r//4,r//3,(65,65,65))
    pts=np.array([[cx+r//2,cy-r//2],[cx+r,cy-r],[cx+r+5,cy-r-8]],np.int32)
    cv2.polylines(frame,[pts],False,(0,190,245),3,cv2.LINE_AA)
    cc(frame,cx+r+5,cy-r-8,6,(0,230,245))
    cv2.putText(frame,"X",(cx-9,cy+7),cv2.FONT_HERSHEY_SIMPLEX,0.65,(190,190,190),2,cv2.LINE_AA)

# ══════════════════════════════════════════════════════════════════════════════
#  PERSISTENT SPLAT LAYER
# ══════════════════════════════════════════════════════════════════════════════
class SplatLayer:
    def __init__(self):
        self.canvas  = np.zeros((WIN_H,WIN_W,4),dtype=np.uint8)
        self._frame  = 0

    def add(self, x, y, color):
        cx,cy=int(x),int(y); random.seed(cx*1000+cy)
        for _ in range(16):
            a2=random.uniform(0,2*math.pi); d=random.randint(4,55)
            px=cx+int(d*math.cos(a2)); py=cy+int(d*0.6*math.sin(a2))
            r2=random.randint(5,18)
            if 0<=px<WIN_W and 0<=py<WIN_H:
                cv2.circle(self.canvas,(px,py),r2,
                           (color[0],color[1],color[2],200),-1,cv2.LINE_AA)
        random.seed()

    def tick(self):
        self._frame=(self._frame+1)%3
        if self._frame==0:
            mask=self.canvas[:,:,3]>0
            self.canvas[:,:,3][mask]=np.clip(
                self.canvas[:,:,3][mask].astype(np.int16)-1,0,255).astype(np.uint8)

    def blit(self, frame):
        if not np.any(self.canvas[:,:,3]):
            return
        mask = self.canvas[:,:,3] > 0
        if not np.any(mask): return
        a   = self.canvas[:,:,3:4].astype(np.float32) / 255.0
        src = self.canvas[:,:,:3]
        dst = frame
        rows, cols = np.where(mask)
        if len(rows) == 0: return
        r0,r1 = rows.min(), rows.max()+1
        c0,c1 = cols.min(), cols.max()+1
        roi_a   = a[r0:r1,c0:c1]
        roi_src = src[r0:r1,c0:c1].astype(np.float32)
        roi_dst = dst[r0:r1,c0:c1].astype(np.float32)
        dst[r0:r1,c0:c1] = np.clip(
            roi_dst*(1-roi_a)+roi_src*roi_a, 0, 255).astype(np.uint8)

# ══════════════════════════════════════════════════════════════════════════════
#  GAME OBJECTS
# ══════════════════════════════════════════════════════════════════════════════
class Particle:
    __slots__=("x","y","vx","vy","life","r","color")
    def __init__(self,x,y,color):
        self.x,self.y=float(x),float(y); self.color=color
        a=random.uniform(0,2*math.pi); s=random.uniform(3,10)
        self.vx,self.vy=s*math.cos(a),s*math.sin(a)-4
        self.life=random.randint(18,35); self.r=random.uniform(3,9)
    def update(self):
        self.vy+=0.4; self.x+=self.vx; self.y+=self.vy
        self.life-=1; self.r=max(1,self.r-0.25)
    def draw(self,frame):
        if 0<self.x<WIN_W and 0<self.y<WIN_H:
            cc(frame,self.x,self.y,self.r,self.color)

class Projectile:
    def __init__(self,mode_cfg,is_bomb=False):
        self.name    = None if is_bomb else random.choice(FRUIT_NAMES)
        self.r       = 40   if is_bomb else FRUITS[self.name]["radius"]
        self.x       = float(random.randint(self.r,WIN_W-self.r))
        self.y       = float(WIN_H+self.r)
        speed        = random.uniform(mode_cfg["speed_min"],mode_cfg["speed_max"])
        angle        = random.uniform(-math.pi*0.8,-math.pi*0.2)
        self.vx      = speed*math.cos(angle)*random.choice([-1,1])
        self.vy      = speed*math.sin(angle)
        self.is_bomb = is_bomb
        self.sliced=False; self.alive=True; self.missed=False
        self.rot=random.uniform(0,360); self.rot_spd=random.uniform(-4,4)
        self.cut_angle=0.0

    def update(self):
        self.vy+=GRAVITY; self.x+=self.vx; self.y+=self.vy; self.rot+=self.rot_spd
        if not self.alive: return
        if self.y>WIN_H+120:
            self.alive=False; self.missed=not self.sliced and not self.is_bomb
        elif self.x<-120 or self.x>WIN_W+120:
            self.alive=False; self.missed=False

    def draw(self,frame):
        if self.is_bomb: _draw_bomb(frame,self.x,self.y)
        else:            draw_fruit_sprite(frame,self.x,self.y,self.rot,self.name)

class SlicedHalf:
    def __init__(self,x,y,name,side,cut_angle):
        self.x,self.y=float(x),float(y)
        self.name=name; self.side=side; self.cut_angle=cut_angle
        self.vx=random.uniform(-3,3)+(5 if side=="right" else -5)
        self.vy=random.uniform(-9,-4)
        self.rot=random.uniform(0,360); self.rot_spd=random.uniform(-7,7)
        self.life=45
    def update(self):
        self.vy+=GRAVITY*0.9; self.x+=self.vx; self.y+=self.vy
        self.rot+=self.rot_spd; self.life-=1
    def draw(self,frame):
        if self.life<=0 or not (0<self.x<WIN_W and 0<self.y<WIN_H): return
        draw_half_sprite(frame,self.x,self.y,self.rot,self.name,self.side,self.life)

class ScorePopup:
    def __init__(self,x,y,text,color=(200,200,255)):
        self.x,self.y=float(x),float(y); self.text=text; self.color=color; self.life=45
    def update(self): self.y-=1.5; self.life-=1
    def draw(self,frame):
        pil_text(frame,self.text,(int(self.x-20),int(self.y)),
                 get_font("Shippori_Mincho.ttf",34),self.color,opacity=self.life/45)

# ══════════════════════════════════════════════════════════════════════════════
#  MAIN GAME
# ══════════════════════════════════════════════════════════════════════════════
class FruitNinjaGame:
    def __init__(self,mode_name,player_name):
        self.mode_name=mode_name; self.player_name=player_name
        self.cfg=MODES[mode_name]; self.reset()

    def reset(self):
        cfg=self.cfg
        self.score=0; self.lives=cfg["lives"]; self.max_lives=cfg["lives"]
        self.projectiles=[]; self.halves=[]; self.particles=[]
        self.popups=[]; self.trail=[]; self.slice_pts=[]; self.slice_effects=[]
        self.spawn_timer=0; self.game_over=False
        self.start_time=time.time(); self.combo=0; self.combo_timer=0
        self.finger_pos=None; self.prev_finger=None
        self.flash_alpha=0; self.flash_color=(0,0,180)
        self.frame_count=0; self.display_score=0
        self.streak=0; self.best_streak=0
        self.time_left=self.cfg.get("duration",60) if self.cfg.get("timed") else None
        self.splat_layer=SplatLayer()

    def maybe_spawn(self):
        self.spawn_timer+=1
        elapsed=time.time()-self.start_time
        interval=max(self.cfg["spawn_min"],int(self.cfg["spawn_base"]-elapsed*0.5))
        cap = 22 if self.cfg.get("timed") else MAX_PROJECTILES
        if self.spawn_timer>=interval:
            self.spawn_timer=0
            if len(self.projectiles)<cap:
                n=random.randint(2,min(5,cap-len(self.projectiles))) if self.cfg.get("timed") \
                  else random.randint(1,min(3,cap-len(self.projectiles)))
                for _ in range(n):
                    self.projectiles.append(
                        Projectile(self.cfg,is_bomb=random.random()<self.cfg["bomb_chance"]))

    def blade_angle(self):
        if len(self.slice_pts)<2: return 0.0
        dx=self.slice_pts[-1][0]-self.slice_pts[-2][0]
        dy=self.slice_pts[-1][1]-self.slice_pts[-2][1]
        return math.degrees(math.atan2(dy,dx))

    def check_slice(self):
        if not self.finger_pos or not self.prev_finger: return
        fx,fy=self.finger_pos; px,py=self.prev_finger
        if math.hypot(fx-px,fy-py)<8: return
        self.slice_pts.append((fx,fy))
        if len(self.slice_pts)>6: self.slice_pts.pop(0)
        self.slice_effects.append([[px,py],[fx,fy],SLICE_TRAIL_FRAMES])
        cut_ang=self.blade_angle(); sliced_n=0
        for proj in self.projectiles:
            if not proj.alive or proj.sliced: continue
            if math.hypot(fx-proj.x,fy-proj.y)<proj.r+12:
                proj.sliced=True; proj.alive=False; proj.cut_angle=cut_ang
                if proj.is_bomb:
                    self.lives=max(0,self.lives-1)
                    self.flash_alpha=200; self.flash_color=(0,0,180); self.combo=0
                    self.streak=0
                    self.popups.append(ScorePopup(fx,fy,"BOMB!",(40,40,220)))
                else:
                    sliced_n+=1; col=FRUITS[proj.name]["inner"]
                    self.halves.append(SlicedHalf(proj.x,proj.y,proj.name,"left",cut_ang))
                    self.halves.append(SlicedHalf(proj.x,proj.y,proj.name,"right",cut_ang))
                    for _ in range(14): self.particles.append(Particle(proj.x,proj.y,col))
                    self.splat_layer.add(proj.x,proj.y,col)
        if sliced_n:
            self.combo+=sliced_n; self.combo_timer=70
            self.streak+=sliced_n
            if self.streak>self.best_streak:
                self.best_streak=self.streak
            bonus=sliced_n*(3 if self.combo>3 else 2 if sliced_n>1 else 1)
            self.score+=bonus
            lbl=f"+{bonus}" if self.combo<2 else f"COMBO x{self.combo}! +{bonus}"
            self.popups.append(ScorePopup(fx,fy,lbl,
                               (0,255,180) if self.combo<3 else (0,200,255)))

    def update(self):
        if self.game_over: return
        if self.cfg.get("timed"):
            elapsed=time.time()-self.start_time
            self.time_left=max(0.0, self.cfg["duration"]-elapsed)
            if self.time_left<=0:
                self.game_over=True; return
        else:
            if self.lives<=0: self.game_over=True; return
        self.frame_count+=1
        self.maybe_spawn(); self.check_slice()
        for p in self.projectiles: p.update()
        for p in self.projectiles:
            if p.missed:
                self.lives=max(0,self.lives-1)
                self.flash_alpha=120; self.flash_color=(0,60,160)
                self.streak=0
                p.missed=False
        self.projectiles=[p for p in self.projectiles if p.alive]
        for h in self.halves: h.update()
        self.halves=[h for h in self.halves if h.life>0]
        if self.frame_count%2==0:
            for p in self.particles: p.update()
        self.particles=[p for p in self.particles if p.life>0]
        for pp in self.popups: pp.update()
        self.popups=[pp for pp in self.popups if pp.life>0]
        self.splat_layer.tick()
        for e in self.slice_effects: e[2]-=1
        self.slice_effects=[e for e in self.slice_effects if e[2]>0]
        if self.combo_timer>0: self.combo_timer-=1
        else: self.combo=0
        if self.flash_alpha>0: self.flash_alpha=max(0,self.flash_alpha-10)
        if self.display_score<self.score:
            self.display_score=min(self.score,
                                   self.display_score+max(1,(self.score-self.display_score)//4))

    def draw(self, frame):
        frame=cv2.flip(frame,1)
        self.splat_layer.blit(frame)
        for h in self.halves: h.draw(frame)
        if self.frame_count%2==0:
            for p in self.particles: p.draw(frame)
        for proj in self.projectiles: proj.draw(frame)
        # Slice trail
        for eff in self.slice_effects:
            pt1,pt2,life=eff; a=life/SLICE_TRAIL_FRAMES
            cv2.line(frame,(int(pt1[0]),int(pt1[1])),(int(pt2[0]),int(pt2[1])),
                     (int(180*a),int(210*a),255),max(1,int(6*a)),cv2.LINE_AA)
            cc(frame,pt2[0],pt2[1],int(9*a),(255,255,255))
        # Finger trail
        for i,pt in enumerate(self.trail):
            a=(i+1)/len(self.trail)
            cc(frame,pt[0],pt[1],max(2,int(7*a)),(int(60*a),int(160*a),255))
        # Flash
        if self.flash_alpha>0:
            fc = self.flash_color
            ov = np.full_like(frame, (fc[0],fc[1],fc[2]), dtype=np.uint8)
            cv2.addWeighted(ov, self.flash_alpha/255,
                            frame, 1-self.flash_alpha/255, 0, frame)

        # ── HUD bar ──────────────────────────────────────────────────────────
        draw_rounded_rect(frame,0,0,WIN_W,72,0,(8,5,10),0.72)
        cv2.line(frame,(0,72),(WIN_W,72),(60,20,20),1,cv2.LINE_AA)

        f_score = get_font("Shippori_Mincho.ttf", 40)
        f_badge = get_font("Shippori_Mincho.ttf", 28)
        f_sub   = get_font("Sawarabi_Mincho.ttf", 22)
        f_streak= get_font("Sawarabi_Mincho.ttf", 20)

        # Score — top-left, vertically centred in HUD bar (bar height=72)
        score_text = f"Score  {self.display_score}"
        pil_text(frame, score_text, (16, 36), f_score, (210,200,255),
                 anchor="lm")   # lm = left edge, vertically midpoint

        # Mode badge — top-centre
        mc={"Easy":(30,140,50),"Medium":(20,120,200),"Hard":(20,20,200),
            "Zen":(120,90,20)}.get(self.mode_name,(80,80,80))
        draw_rounded_rect(frame,WIN_W//2-65,10,130,52,6,mc,0.85)
        pil_text(frame, self.mode_name, (WIN_W//2, 36), f_badge, (240,235,220),
                 anchor="mt")

        # Player name — bottom-left, guaranteed inside screen
        pil_text(frame, self.player_name, (14, WIN_H-10), f_sub, (130,110,90),
                 anchor="lb")

        # Best streak — bottom-right, guaranteed inside screen
        if self.best_streak > 0:
            pil_text(frame, f"Best Streak  {self.best_streak}",
                     (WIN_W-14, WIN_H-10), f_streak, (180,160,120), anchor="rb")

        # Timer (Zen) or lives
        if self.cfg.get("timed") and self.time_left is not None:
            t=self.time_left; f_timer=get_font("Shippori_Mincho.ttf",38)
            col=(0,200,100) if t>20 else (0,160,255) if t>10 else (0,60,220)
            pil_text(frame, f"{int(t)+1:02d}", (WIN_W-14, 36), f_timer, col,
                     anchor="rt")
        else:
            draw_lives(frame, self.lives, self.max_lives)

        for pp in self.popups: pp.draw(frame)

        if self.combo>1 and self.combo_timer>0:
            pil_text_glow(frame,f"COMBO x{self.combo}",
                          (WIN_W//2,WIN_H//2-50),get_font("Zen_Antique.ttf",52),
                          (220,220,255),(120,20,20),anchor="mt")

        # ── GAME OVER overlay ─────────────────────────────────────────────────
        if self.game_over:
            ov=np.full_like(frame,(5,3,8),dtype=np.uint8)
            cv2.addWeighted(ov,0.78,frame,0.22,0,frame)

            # Panel — fixed size, centred
            pw, ph = 680, 320
            px0 = WIN_W//2 - pw//2
            py0 = WIN_H//2 - ph//2
            cv2.rectangle(frame,(px0,py0),(px0+pw,py0+ph),(8,5,12),-1)
            cv2.rectangle(frame,(px0,py0),(px0+pw,py0+ph),(80,25,25),2,cv2.LINE_AA)

            f_big = get_font("Zen_Antique.ttf",  72)
            f_med = get_font("Shippori_Mincho.ttf", 42)
            f_sm  = get_font("Sawarabi_Mincho.ttf", 24)

            cx = WIN_W // 2   # horizontal centre

            # "GAME OVER" — centred, 40px below panel top
            pil_text_glow(frame, "GAME OVER", (cx, py0+40), f_big,
                          (220,210,255),(130,15,15), anchor="mt")

            # Divider
            div_y = py0 + 128
            cv2.line(frame,(px0+20, div_y),(px0+pw-20, div_y),(60,20,20),1,cv2.LINE_AA)

            # Score
            pil_text(frame, f"Score:  {self.score}", (cx, div_y+14),
                     f_med, (210,200,240), anchor="mt")

            # Best streak
            pil_text(frame, f"Best Streak:  {self.best_streak}",
                     (cx, div_y+68), f_sm, (180,160,120), anchor="mt")

            # Player — mode
            pil_text(frame, f"{self.player_name}  —  {self.mode_name}",
                     (cx, div_y+100), f_sm, (140,120,100), anchor="mt")

            # Second divider
            div2_y = py0 + ph - 56
            cv2.line(frame,(px0+20,div2_y),(px0+pw-20,div2_y),(60,20,20),1,cv2.LINE_AA)

            # Controls hint
            pil_text(frame, "R = Play Again          Q = Main Menu",
                     (cx, div2_y+10), f_sm, (200,180,140), anchor="mt")

        return frame

# ══════════════════════════════════════════════════════════════════════════════
#  PRE-BUILT BACKGROUND GRADIENT
# ══════════════════════════════════════════════════════════════════════════════
_BG_GRADIENT = np.zeros((WIN_H, WIN_W, 3), dtype=np.uint8)
_ys = np.linspace(0, 1, WIN_H, dtype=np.float32)
_BG_GRADIENT[:,:,0] = (14+_ys*24).astype(np.uint8)[:,None]
_BG_GRADIENT[:,:,1] = (3 +_ys*5 ).astype(np.uint8)[:,None]
_BG_GRADIENT[:,:,2] = (3 +_ys*6 ).astype(np.uint8)[:,None]

# ══════════════════════════════════════════════════════════════════════════════
#  MENU
# ══════════════════════════════════════════════════════════════════════════════
class Menu:
    def __init__(self,data):
        self.data=data; self.state="main"; self.selected=0
        self.active_player=None; self.active_mode="Medium"
        self.active_category="Classic"
        self.typing_name=""; self.message=""; self.message_timer=0

    def handle_key(self,key):
        if self.state=="main":
            items=["Play","Leaderboard","Quit"]
            if key in (ord('w'),82):   self.selected=(self.selected-1)%len(items)
            elif key in (ord('s'),84): self.selected=(self.selected+1)%len(items)
            elif key in (13,ord(' ')):
                if items[self.selected]=="Play":          self.state="select_profile"; self.selected=0
                elif items[self.selected]=="Leaderboard": self.state="leaderboard"
                elif items[self.selected]=="Quit":        return "quit"
        elif self.state=="select_profile":
            profiles=list(self.data["profiles"].keys())
            items=profiles+["+ New Profile","< Back"]
            if key in (ord('w'),82):   self.selected=(self.selected-1)%len(items)
            elif key in (ord('s'),84): self.selected=(self.selected+1)%len(items)
            elif key in (13,ord(' ')):
                ch=items[self.selected]
                if ch=="< Back":          self.state="main"; self.selected=0
                elif ch=="+ New Profile": self.state="new_profile"; self.typing_name=""
                else:
                    self.active_player=ch; self.state="select_mode"; self.selected=1
        elif self.state=="new_profile":
            if key==13:
                name=self.typing_name.strip()
                if name and name not in self.data["profiles"]:
                    self.data["profiles"][name]={"best":{k:0 for k in MODES}}
                    save_data(self.data); self.active_player=name
                    self.state="select_mode"; self.selected=1
                else: self.message="Name empty or already taken!"; self.message_timer=90
            elif key==8:  self.typing_name=self.typing_name[:-1]
            elif key==27: self.state="select_profile"
            elif 32<=key<=126 and len(self.typing_name)<14:
                self.typing_name+=chr(key)
        elif self.state=="select_mode":
            items=MODE_CATEGORIES+["< Back"]
            if key in (ord('w'),82):   self.selected=(self.selected-1)%len(items)
            elif key in (ord('s'),84): self.selected=(self.selected+1)%len(items)
            elif key in (13,ord(' ')):
                ch=items[self.selected]
                if ch=="< Back":
                    self.state="select_profile"; self.selected=0
                elif ch=="Zen":
                    self.active_mode="Zen"; return "start"
                else:
                    self.active_category=ch
                    self.state="select_difficulty"; self.selected=1
        elif self.state=="select_difficulty":
            items=list(CLASSIC_DIFFICULTIES.keys())+["< Back"]
            if key in (ord('w'),82):   self.selected=(self.selected-1)%len(items)
            elif key in (ord('s'),84): self.selected=(self.selected+1)%len(items)
            elif key in (13,ord(' ')):
                ch=items[self.selected]
                if ch=="< Back": self.state="select_mode"; self.selected=0
                else:            self.active_mode=ch; return "start"
        elif self.state=="leaderboard":
            if key in (ord('q'),27,ord('b')): self.state="main"; self.selected=0
        return None

    def _bg(self,frame):
        np.copyto(frame, _BG_GRADIENT)
        update_mouse_velocity()
        for p in PETALS:
            p.update(_mouse_vx,_mouse_vy,_mouse_x,_mouse_y)
            p.draw(frame)
        cv2.line(frame,(0,0),(0,WIN_H),(40,15,15),3)
        cv2.line(frame,(WIN_W-1,0),(WIN_W-1,WIN_H),(40,15,15),3)

    def _title(self,frame):
        f=get_font("Zen_Antique.ttf",62)
        pil_text_glow(frame,"FRUIT NINJA",(WIN_W//2,72),
                      f,(225,218,255),(120,18,18),anchor="mt")
        f2=get_font("Sawarabi_Mincho.ttf",21)
        pil_text(frame,"Samurai Dojo",(WIN_W//2,138),f2,(140,115,90),anchor="mt")
        cw=320; ly=172
        cv2.line(frame,(WIN_W//2-cw,ly),(WIN_W//2+cw,ly),(50,18,18),1,cv2.LINE_AA)

    def _item(self, frame, text, cy, selected, color=(200,195,220), sub=None):
        f_size = 38 if selected else 30
        f      = get_font("Shippori_Mincho.ttf", f_size)
        fsub   = get_font("Sawarabi_Mincho.ttf", 19)

        tmp = Image.new("RGBA",(1,1))
        bb  = ImageDraw.Draw(tmp).textbbox((0,0), text, font=f)
        tw  = bb[2] - bb[0]
        th  = bb[3] - bb[1]
        top_gap = bb[1]

        pad_x, pad_y = 36, 14
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        bx = WIN_W//2 - bw//2
        by = cy - bh//2

        if selected:
            draw_rounded_rect(frame, bx, by, bw, bh, 6, (40,10,10), 0.85)
            cv2.rectangle(frame,(bx,by),(bx+bw,by+bh),(100,25,25),1,cv2.LINE_AA)

        text_y = by + pad_y - top_gap
        pil_text(frame, text, (WIN_W//2, text_y), f,
                 (230,220,255) if selected else color, anchor="mt")

        if sub and selected:
            bb2    = ImageDraw.Draw(tmp).textbbox((0,0), sub, font=fsub)
            sub_tg = bb2[1]
            sub_y  = by + bh + 6 - sub_tg
            pil_text(frame, sub, (WIN_W//2, sub_y), fsub,
                     (160,140,110), anchor="mt")

    def draw(self,frame):
        self._bg(frame)
        if   self.state=="main":              self._draw_main(frame)
        elif self.state=="select_profile":    self._draw_profiles(frame)
        elif self.state=="new_profile":       self._draw_new_profile(frame)
        elif self.state=="select_mode":       self._draw_mode(frame)
        elif self.state=="select_difficulty": self._draw_difficulty(frame)
        elif self.state=="leaderboard":       self._draw_leaderboard(frame)
        if self.message_timer>0:
            pil_text(frame,self.message,(WIN_W//2,WIN_H-45),
                     get_font("Sawarabi_Mincho.ttf",22),(80,80,210),anchor="mt")
            self.message_timer-=1
        return frame

    def _draw_main(self,frame):
        self._title(frame)
        items=["Play","Leaderboard","Quit"]
        for i,item in enumerate(items):
            self._item(frame, item, 300+i*95, i==self.selected)
        pil_text(frame,"W / S  or  Arrows  ·  Enter to select",
                 (WIN_W//2,WIN_H-28),get_font("Sawarabi_Mincho.ttf",18),
                 (80,70,60),anchor="mt")

    def _draw_profiles(self,frame):
        self._title(frame)
        pil_text(frame,"Select Profile",(WIN_W//2,178),
                 get_font("Shippori_Mincho.ttf",30),(160,140,110),anchor="mt")
        profiles=list(self.data["profiles"].keys())
        items=profiles+["+ New Profile","< Back"]
        for i,item in enumerate(items):
            self._item(frame, item, 255+i*78, i==self.selected)

    def _draw_new_profile(self,frame):
        self._title(frame)
        pil_text(frame,"Enter Your Name",(WIN_W//2,172),
                 get_font("Shippori_Mincho.ttf",30),(160,140,110),anchor="mt")
        bx=WIN_W//2-210; by=270; bw=420; bh=60
        draw_rounded_rect(frame,bx,by,bw,bh,6,(28,14,14),0.88)
        cv2.rectangle(frame,(bx,by),(bx+bw,by+bh),(80,25,25),1,cv2.LINE_AA)
        cursor="_" if int(time.time()*2)%2==0 else ""
        f_inp=get_font("Shippori_Mincho.ttf",36)
        pil_text(frame,self.typing_name+cursor,(bx+16,by+bh//2-18),
                 f_inp,(220,210,240))
        pil_text(frame,"Enter = confirm   Esc = back",
                 (WIN_W//2,WIN_H-30),get_font("Sawarabi_Mincho.ttf",18),
                 (80,70,60),anchor="mt")

    def _draw_mode(self,frame):
        self._title(frame)
        pil_text(frame,f"Player: {self.active_player}  —  Select Mode",
                 (WIN_W//2,185),get_font("Shippori_Mincho.ttf",28),
                 (150,130,100),anchor="mt")
        items=MODE_CATEGORIES+["< Back"]
        # Classic = light silver, Zen = golden
        mc={"Classic":(185,185,195),"Zen":(30,165,210)}
        subs={"Classic":"Choose Easy / Medium / Hard",
              "Zen":"60 sec  ·  No bombs  ·  Pure score"}
        for i,item in enumerate(items):
            sel=i==self.selected
            sub=subs.get(item) if sel else None
            col=mc.get(item,(160,150,130))
            self._item(frame,item,310+i*110,sel,color=col,sub=sub)

    def _draw_difficulty(self,frame):
        self._title(frame)
        pil_text(frame,f"Classic  —  Select Difficulty",
                 (WIN_W//2,185),get_font("Shippori_Mincho.ttf",28),
                 (150,130,100),anchor="mt")
        items=list(CLASSIC_DIFFICULTIES.keys())+["< Back"]
        mc={"Easy":(25,130,45),"Medium":(18,110,190),"Hard":(18,18,190)}
        for i,item in enumerate(items):
            sel=i==self.selected
            sub=None
            if sel and item in CLASSIC_DIFFICULTIES:
                cfg=CLASSIC_DIFFICULTIES[item]
                sub=f"Lives: {cfg['lives']}   Bombs: {int(cfg['bomb_chance']*100)}%"
            col=tuple(min(255,c+50) for c in mc.get(item,(100,100,100))) \
                if item in mc else (160,150,130)
            self._item(frame,item,278+i*100,sel,color=col,sub=sub)

    def _draw_leaderboard(self,frame):
        self._title(frame)
        pil_text(frame,"Leaderboard",(WIN_W//2,175),
                 get_font("Zen_Antique.ttf",44),(220,210,255),anchor="mt")
        entries=[]
        for pname,pd in self.data["profiles"].items():
            for mode,score in pd["best"].items():
                if score>0: entries.append((score,pname,mode))
        entries.sort(reverse=True); top=entries[:10]
        if not top:
            pil_text(frame,"No scores yet — play a game!",
                     (WIN_W//2,360),get_font("Sawarabi_Mincho.ttf",24),
                     (100,90,80),anchor="mt")
        else:
            fh=get_font("Shippori_Mincho.ttf",26)
            fr=get_font("Sawarabi_Mincho.ttf",22)
            xs=[WIN_W//2-320,WIN_W//2-200,WIN_W//2+60,WIN_W//2+210]
            y0=248
            for j,hdr in enumerate(["#","Player","Mode","Score"]):
                pil_text(frame,hdr,(xs[j],y0),fh,(160,130,90))
            cv2.line(frame,(WIN_W//2-330,y0+14),(WIN_W//2+270,y0+14),(60,20,20),1)
            mc2={"Easy":(25,150,50),"Medium":(20,120,200),"Hard":(20,20,200)}
            rc=[(180,160,80),(160,160,160),(140,100,60)]
            for i,(score,pname,mode) in enumerate(top):
                y=y0+34+i*40
                pil_text(frame,f"{i+1}",(xs[0],y),fr,rc[i] if i<3 else (120,110,100))
                pil_text(frame,pname[:12],(xs[1],y),fr,(200,190,210))
                pil_text(frame,mode,(xs[2],y),fr,mc2.get(mode,(150,150,150)))
                pil_text(frame,str(score),(xs[3],y),fr,(200,210,255))
        pil_text(frame,"Q  /  B  —  back to menu",
                 (WIN_W//2,WIN_H-28),get_font("Sawarabi_Mincho.ttf",18),
                 (70,60,55),anchor="mt")

# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    cap=cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIN_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT,WIN_H)
    cv2.namedWindow("Fruit Ninja Cam",cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Fruit Ninja Cam",WIN_W,WIN_H)
    cv2.setMouseCallback("Fruit Ninja Cam",_mouse_callback)

    data=load_data(); menu=Menu(data); game=None; state="menu"
    prev_time=time.time()

    while True:
        ret,frame=cap.read()
        if not ret: break
        frame=cv2.resize(frame,(WIN_W,WIN_H))

        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
        mp_image=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
        hand_detector.detect_async(mp_image,int(time.time()*1000))

        key=cv2.waitKey(1)&0xFF

        if state=="menu":
            result=menu.handle_key(key)
            if result=="quit": break
            elif result=="start":
                game=FruitNinjaGame(menu.active_mode,menu.active_player)
                state="game"
            frame=menu.draw(frame)

        else:
            game.prev_finger=game.finger_pos
            game.finger_pos =_finger_pos_global
            if game.finger_pos:
                game.trail.append(game.finger_pos)
                if len(game.trail)>TRAIL_LEN: game.trail.pop(0)
            else: game.trail.clear()

            game.update()
            frame=game.draw(frame)

            if game.game_over:
                if key==ord('r'):
                    pname=game.player_name; mode=game.mode_name
                    pb=data["profiles"][pname]["best"].get(mode,0)
                    if game.score>pb:
                        data["profiles"][pname]["best"][mode]=game.score; save_data(data)
                    sk_key=f"streak_{mode}"
                    if game.best_streak>data["profiles"][pname].get(sk_key,0):
                        data["profiles"][pname][sk_key]=game.best_streak; save_data(data)
                    game.reset()
                elif key==ord('q'):
                    pname=game.player_name; mode=game.mode_name
                    pb=data["profiles"][pname]["best"].get(mode,0)
                    if game.score>pb:
                        data["profiles"][pname]["best"][mode]=game.score; save_data(data)
                    sk_key=f"streak_{mode}"
                    if game.best_streak>data["profiles"][pname].get(sk_key,0):
                        data["profiles"][pname][sk_key]=game.best_streak; save_data(data)
                    state="menu"; menu.state="main"; menu.selected=0; game=None
            else:
                if key==ord('q'):
                    state="menu"; menu.state="main"; menu.selected=0; game=None

        now=time.time(); fps=1.0/max(0.001,now-prev_time); prev_time=now
        cv2.putText(frame,f"FPS:{fps:.0f}",(WIN_W-80,WIN_H-10),
                    cv2.FONT_HERSHEY_SIMPLEX,0.5,(40,35,45),1,cv2.LINE_AA)
        cv2.imshow("Fruit Ninja Cam",frame)

    cap.release(); cv2.destroyAllWindows(); hand_detector.close()

if __name__=="__main__":
    main()
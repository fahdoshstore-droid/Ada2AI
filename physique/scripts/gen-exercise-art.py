# Generates physique/public/exercises/*.svg  (usage: python3 gen-exercise-art.py ../public/exercises)
# Side-view figure rig: poses are joint angles / IK targets; A = start, B = end (ghost + path).
import math, sys, os
W, H = 320, 220
GROUND = 206
T_L, UA, FA, TH, SHN = 52, 30, 28, 44, 42
TEAL = "#00DCC8"

def d(a): r = math.radians(a); return (math.cos(r), math.sin(r))
def add(p, q, k=1): return (p[0] + q[0]*k, p[1] + q[1]*k)

def ik(p0, p2, l1, l2, s):
    dx, dy = p2[0]-p0[0], p2[1]-p0[1]
    dist = max(1e-6, math.hypot(dx, dy))
    dd = min(max(dist, abs(l1-l2)+0.5), l1+l2-0.5)
    ux, uy = dx/dist, dy/dist
    a = (l1*l1 - l2*l2 + dd*dd) / (2*dd)
    h = math.sqrt(max(0, l1*l1 - a*a))
    return (p0[0]+ux*a - s*uy*h, p0[1]+uy*a + s*ux*h)

def solve(P):
    hip = P["hip"]; t = P.get("t", -90)
    sh = add(hip, d(t), T_L)
    sh = (sh[0], sh[1] + P.get("sh_dy", 0))
    head = add(sh, d(P.get("head", t)), 19)
    arm = P["arm"]
    if arm[0] == "ang":
        el = add(sh, d(arm[1]), UA); wr = add(el, d(arm[2]), FA)
    else:
        if arm[0] == "rel": tgt = (sh[0]+arm[1], sh[1]+arm[2])
        else: tgt = (arm[1], arm[2])
        el = ik(sh, tgt, UA, FA, arm[3]); wr = add(el, d(math.degrees(math.atan2(tgt[1]-el[1], tgt[0]-el[0]))), FA)
        wr = tgt if math.hypot(tgt[0]-sh[0], tgt[1]-sh[1]) <= UA+FA else wr
    leg = P["leg"]
    if leg[0] == "ang":
        kn = add(hip, d(leg[1]), TH); an = add(kn, d(leg[2]), SHN)
    else:
        an = (leg[1], leg[2]); kn = ik(hip, an, TH, SHN, leg[3])
    return dict(hip=hip, sh=sh, head=head, el=el, wr=wr, kn=kn, an=an, ft=P.get("ft", 0), t=t)

def seg(a, b, w, col, op=1, extra=""):
    return f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{col}" stroke-width="{w}" stroke-linecap="round" opacity="{op}" {extra}/>'

def foot(j, w, col, op=1):
    a = j["an"]; fr = math.radians(j["ft"])
    toe = (a[0] + 15*math.cos(fr), a[1] + 15*math.sin(fr))
    return seg(a, toe, w, col, op)

def figure(j, hl, ghost=False, far=False):
    off = (6, -3) if far else (0, 0)
    g = lambda p: (p[0]+off[0], p[1]+off[1])
    if ghost: c_body = c_limb = TEAL; op = 0.0
    c_limb = "#5f6f87" if far else "#a9b8cc"; c_hl = "#00b8a8" if far else TEAL
    c_tor = "#7f90a8"
    o = ""
    # legs then arm; torso drawn by caller for near pass
    th_c = c_hl if "thigh" in hl else c_limb
    sh_c = c_hl if "shin" in hl else c_limb
    ua_c = c_hl if "uarm" in hl else c_limb
    fa_c = c_hl if "farm" in hl else c_limb
    o += seg(g(j["hip"]), g(j["kn"]), 13, th_c) + seg(g(j["kn"]), g(j["an"]), 10, sh_c) + foot({**j, "an": g(j["an"])}, 8, sh_c)
    o += seg(g(j["sh"]), g(j["el"]), 9.5, ua_c) + seg(g(j["el"]), g(j["wr"]), 8, fa_c)
    return o

def torso(j, col="#7f90a8"):
    return (seg(j["hip"], j["sh"], 22, col) + seg(j["hip"], j["sh"], 9, "#ffffff", 0.09) +
            seg(j["sh"], j["head"], 7, "#93a3ba") +
            f'<circle cx="{j["head"][0]:.1f}" cy="{j["head"][1]:.1f}" r="10.5" fill="#a9b8cc"/>')

def ghost(j, hl):
    o = '<g opacity="0.30" stroke-dasharray="1 0">'
    for a, b, w in ((j["hip"], j["sh"], 20), (j["hip"], j["kn"], 11), (j["kn"], j["an"], 9), (j["sh"], j["el"], 8), (j["el"], j["wr"], 7)):
        o += seg(a, b, w, TEAL)
    o += f'<circle cx="{j["head"][0]:.1f}" cy="{j["head"][1]:.1f}" r="10" fill="{TEAL}"/></g>'
    return o

def lerp(a, b, f): return (a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f)

def equip_hand(kind, p, r=13):
    if kind == "bb":
        return (f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{r}" fill="#2a364b" stroke="#c4d0e0" stroke-width="2.5"/>'
                f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{r*0.42:.1f}" fill="#c4d0e0"/>')
    if kind == "db":
        return (f'<rect x="{p[0]-8:.1f}" y="{p[1]-6.5:.1f}" width="16" height="13" rx="3.5" fill="#2a364b" stroke="#c4d0e0" stroke-width="2.2"/>')
    if kind == "grip":
        return f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="5.5" fill="#c4d0e0"/>'
    if kind == "ez":
        return equip_hand("bb", p, 11)
    return ""

def render(E):
    A, B = solve(E["A"]), solve(E["B"])
    if E.get("swap"): A, B = B, A
    hl = E.get("hl", [])
    ground = E.get("ground", GROUND)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" fill="none" role="img" aria-label="{E["name"]}">',
         '<defs><radialGradient id="bg" cx="50%" cy="42%" r="75%"><stop offset="0" stop-color="#14213a"/><stop offset="1" stop-color="#0a1020"/></radialGradient>',
         f'<radialGradient id="gl"><stop offset="0" stop-color="{TEAL}" stop-opacity=".85"/><stop offset=".55" stop-color="{TEAL}" stop-opacity=".25"/><stop offset="1" stop-color="{TEAL}" stop-opacity="0"/></radialGradient>',
         '<linearGradient id="fl" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".22"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>',
         f'<rect width="{W}" height="{H}" rx="18" fill="url(#bg)"/>',
         f'<ellipse cx="{(A["hip"][0]+B["hip"][0])/2:.0f}" cy="{(A["hip"][1]+B["hip"][1])/2:.0f}" rx="120" ry="80" fill="{TEAL}" opacity=".05"/>']
    if E.get("floor", True):
        o.append(f'<rect x="28" y="{ground}" width="264" height="1.6" rx=".8" fill="url(#fl)"/>')
    # equipment behind
    bk = E.get("back", ""); o.append(bk(A, B) if callable(bk) else bk)
    o.append(ghost(B, hl))
    for J in (A,):
        o.append(figure(J, [], far=True) if E.get("far", True) else "")
        o.append(torso(J))
        o.append(figure(J, hl))
    # muscle glow
    gp = lerp(A[E["glow"][0]], A[E["glow"][1]], E["glow"][2])
    o.append(f'<circle cx="{gp[0]:.1f}" cy="{gp[1]:.1f}" r="{E["glow"][3]}" fill="url(#gl)" style="mix-blend-mode:screen"/>')
    # equipment front
    fr = E.get("front", ""); o.append(fr(A, B) if callable(fr) else fr)
    if E.get("cable"):
        cx_, cy_, pul = E["cable"]
        o.append(f'<path d="M{cx_} {cy_}L{A["wr"][0]:.1f} {A["wr"][1]:.1f}" stroke="#7d8da6" stroke-width="2"/>')
        if pul: o.append(f'<circle cx="{cx_}" cy="{cy_}" r="6" fill="#1e2a40" stroke="#5f6f87" stroke-width="2"/>')
    if E.get("hand"):
        o.append(equip_hand(E["hand"], A["wr"], E.get("hr", 13)))
        o.append(f'<g opacity=".35">{equip_hand(E["hand"], B["wr"], E.get("hr", 13))}</g>')
    # motion path (hand A -> B)
    if E.get("path", True):
        a, b = A["wr"] if E.get("track", "wr") == "wr" else A[E["track"]], B["wr"] if E.get("track", "wr") == "wr" else B[E["track"]]
        mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
        dx, dy = b[0]-a[0], b[1]-a[1]; L = math.hypot(dx, dy) or 1
        bow = E.get("bow", 0.28) * L
        cx, cy = mx - dy/L*bow, my + dx/L*bow
        ang = math.degrees(math.atan2(b[1]-cy, b[0]-cx))
        o.append(f'<path d="M{a[0]:.1f} {a[1]:.1f}Q{cx:.1f} {cy:.1f} {b[0]:.1f} {b[1]:.1f}" stroke="{TEAL}" stroke-width="2.6" stroke-linecap="round" stroke-dasharray="2 6"/>')
        h1, h2 = d(ang+150), d(ang-150)
        o.append(f'<path d="M{b[0]+h1[0]*9:.1f} {b[1]+h1[1]*9:.1f}L{b[0]:.1f} {b[1]:.1f}L{b[0]+h2[0]*9:.1f} {b[1]+h2[1]*9:.1f}" stroke="{TEAL}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>')
    o.append('</svg>')
    return "\n".join(o)

# ───────── helpers for equipment shapes ─────────
def rect(x, y, w, h, r=4, fill="#1e2a40", stroke="#3a4a66"):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
def line(x1, y1, x2, y2, w=3, col="#3a4a66"):
    return f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{col}" stroke-width="{w}" stroke-linecap="round"/>'
def bench(x1, x2, y, th=9):
    return rect(x1, y, x2-x1, th) + line(x1+16, y+th, x1+16, GROUND, 4) + line(x2-16, y+th, x2-16, GROUND, 4)
def tilt_pad(p1, p2, w=14):
    return f'<path d="M{p1[0]} {p1[1]}L{p2[0]} {p2[1]}" stroke="#1e2a40" stroke-width="{w}" stroke-linecap="round"/><path d="M{p1[0]} {p1[1]}L{p2[0]} {p2[1]}" stroke="#3a4a66" stroke-width="1.5" stroke-linecap="round" opacity=".6"/>'
def cable(wr_src, anchor):
    return f'<path d="M{anchor[0]} {anchor[1]}L{wr_src[0]:.1f} {wr_src[1]:.1f}" stroke="#7d8da6" stroke-width="2"/><circle cx="{anchor[0]}" cy="{anchor[1]}" r="6" fill="#1e2a40" stroke="#5f6f87" stroke-width="2"/>'

ST = (150, 118)
def stand(**kw):
    P = dict(hip=ST, t=-90, leg=("ang", 90, 90))
    P.update(kw); return P

EX = []
def add_ex(i, slug, name, **kw): EX.append(dict(i=i, slug=slug, name=name, **kw))

# flat bench base (lying, head left)
def lying(hip=(205,140), t=180, **kw):
    P = dict(hip=hip, t=t, leg=("an", 250, 186, -1)); P.update(kw); return P
BENCH = bench(96, 244, 149)
BENCH_BEHIND = BENCH

add_ex(1, "bench-press", "Bench Press", hand="bb", back=BENCH, ground=186, hl=["uarm"], glow=("sh","hip",.3,24),
    A=lying(arm=("abs",150,121,1)), B=lying(arm=("abs",154,82,1)))
# incline
inc_pad = tilt_pad((128,168),(200,112),16)
add_ex(2, "incline-barbell-bench-press", "Incline Barbell Bench Press", hand="bb", back=inc_pad+line(200,112,200,206,0.1), ground=190, hl=["uarm"], glow=("sh","hip",.2,22),
    A=dict(hip=(190,148),t=-125,leg=("an",240,190,-1),arm=("abs",152,92,1)), B=dict(hip=(190,148),t=-125,leg=("an",240,190,-1),arm=("abs",152,50,1)))
dec_pad = tilt_pad((112,150),(210,122),16)
add_ex(3, "decline-barbell-bench-press", "Decline Barbell Bench Press", hand="bb", back=dec_pad, ground=186, hl=["uarm"], glow=("sh","hip",.25,22),
    A=dict(hip=(205,128),t=162,leg=("an",244,170,-1),arm=("abs",156,128,1)), B=dict(hip=(205,128),t=162,leg=("an",244,170,-1),arm=("abs",160,88,1)))
add_ex(4, "flat-dumbbell-fly", "Flat Dumbbell Fly", hand="db", back=BENCH, ground=186, hl=["uarm","farm"], glow=("sh","hip",.3,26),
    A=lying(arm=("abs",132,172,1)), B=lying(arm=("abs",153,88,1)), bow=-0.1)
add_ex(5, "flat-dumbbell-bench-press", "Flat Dumbbell Bench Press", hand="db", back=BENCH, ground=186, hl=["uarm"], glow=("sh","hip",.3,24),
    A=lying(arm=("abs",148,124,1)), B=lying(arm=("abs",154,84,1)))
add_ex(6, "reverse-grip-cable-triceps-pushdown", "Reverse-Grip Cable Triceps Pushdown",
    cable=(186,20,True), hand="grip", hl=["uarm"], glow=("sh","el",.55,19),
    A=stand(arm=("rel",20,16,-1)), B=stand(arm=("rel",8,56,-1)))
add_ex(7, "bench-dips", "Bench Dips", back=bench(54,124,148), ground=206, hl=["uarm"], glow=("sh","el",.5,19),
    A=dict(hip=(152,176),t=-86,leg=("an",236,200,-1),arm=("abs",108,146,-1)), B=dict(hip=(152,150),t=-88,leg=("an",236,200,-1),arm=("abs",108,146,-1)), bow=0)
dipbars = rect(118,136,70,6,3,"#7d8da6","#9fb0c6")+line(128,142,128,206,4)+line(178,142,178,206,4)
add_ex(8, "parallel-bar-dips", "Parallel Bar Dips", back=dipbars, hl=["uarm"], glow=("sh","el",.5,20), ground=206,
    A=dict(hip=(150,142),t=-100,leg=("ang",105,165),arm=("abs",152,134,1)), B=dict(hip=(150,120),t=-90,leg=("ang",100,160),arm=("abs",152,134,1)))
pbar = line(70,34,230,34,5,"#7d8da6")+line(70,34,70,206,4,"#2a364b")+line(230,34,230,206,4,"#2a364b")
pbar = line(70,22,230,22,5,"#7d8da6")+line(70,22,70,206,4,"#2a364b")+line(230,22,230,206,4,"#2a364b")
add_ex(9, "pull-up", "Pull-up", back=pbar, hl=["uarm","farm"], glow=("sh","hip",.15,26), ground=206, floor=False,
    A=dict(hip=(150,134),t=-90,leg=("ang",100,165),arm=("abs",152,22,1)), B=dict(hip=(150,104),t=-90,leg=("ang",100,170),arm=("abs",152,22,1)))
add_ex(10, "one-arm-dumbbell-row", "One-Arm Dumbbell Row", hand="db", back=bench(196,262,150,9), hl=["uarm"], glow=("sh","hip",.35,22),
    A=dict(hip=(146,112),t=-22,leg=("an",140,206,-1),arm=("rel",2,56,1),head=-30), B=dict(hip=(146,112),t=-22,leg=("an",140,206,-1),arm=("rel",-20,22,1),head=-30), bow=0.15)
add_ex(11, "cable-row", "Cable Row", back=rect(110,170,56,10,4)+line(280,100,280,206,5)+rect(268,128,24,18,5), cable=(280,128,False), hl=["uarm"], glow=("sh","hip",.3,24), floor=True,
    A=dict(hip=(130,158),t=-78,leg=("an",204,176,-1),arm=("abs",186,118,1)), B=dict(hip=(130,158),t=-100,leg=("an",204,176,-1),arm=("abs",150,120,1)), hand="grip")
add_ex(12, "standing-barbell-row", "Standing Barbell Row", hand="bb", hl=["uarm"], glow=("sh","hip",.35,24),
    A=dict(hip=(138,108),t=-34,leg=("an",146,206,1),arm=("rel",2,58,1),head=-40), B=dict(hip=(138,108),t=-34,leg=("an",146,206,1),arm=("rel",-14,30,1),head=-40), bow=0.12)
add_ex(13, "wide-grip-front-lat-pulldown", "Wide-Grip Front Lat Pulldown", back=rect(100,178,70,9,4)+rect(124,166,60,10,4), hl=["uarm"], glow=("sh","hip",.35,24),
    A=dict(hip=(150,162),t=-96,leg=("an",198,206,-1),arm=("abs",148,44,1)), B=dict(hip=(150,162),t=-104,leg=("an",198,206,-1),arm=("abs",152,106,1)), cable=(150,6,False), hand="bb", hr=5)
add_ex(14, "standing-barbell-curl", "Standing Barbell Curl", hand="bb", hr=11, hl=["farm","uarm"], glow=("sh","el",.55,18),
    A=stand(arm=("rel",8,58,-1)), B=stand(arm=("rel",32,6,-1)))
add_ex(15, "ez-bar-preacher-curl", "EZ-Bar Preacher Curl", hand="ez", back=tilt_pad((150,108),(192,150),20)+line(176,150,176,206,5)+rect(100,166,60,9,4), hl=["uarm"], glow=("sh","el",.55,19),
    A=dict(hip=(130,160),t=-92,leg=("an",178,206,-1),arm=("abs",186,148,1)), B=dict(hip=(130,160),t=-92,leg=("an",178,206,-1),arm=("abs",170,98,1)))
add_ex(16, "incline-dumbbell-curl", "Incline Dumbbell Curl", hand="db", back=tilt_pad((140,176),(206,118),16), ground=206, hl=["uarm"], glow=("sh","el",.6,19),
    A=dict(hip=(190,150),t=-125,leg=("an",234,206,-1),arm=("rel",-10,58,1)), B=dict(hip=(190,150),t=-125,leg=("an",234,206,-1),arm=("rel",26,10,1)))
add_ex(17, "concentration-dumbbell-curl", "Concentration Dumbbell Curl", hand="db", back=rect(96,154,100,9,4)+line(110,163,110,206,4)+line(184,163,184,206,4), hl=["uarm","farm"], glow=("sh","el",.55,18),
    A=dict(hip=(142,146),t=-48,leg=("an",212,206,-1),arm=("abs",188,150,1)), B=dict(hip=(142,146),t=-48,leg=("an",212,206,-1),arm=("abs",198,92,1)))
add_ex(18, "machine-shoulder-press", "Machine Shoulder Press", back=tilt_pad((112,92),(112,168),16)+rect(100,170,80,9,4)+line(190,40,190,206,5), hl=["uarm"], glow=("sh","hip",-.1,22),
    A=dict(hip=(150,162),t=-92,leg=("an",196,206,-1),arm=("abs",174,86,1)), B=dict(hip=(150,162),t=-92,leg=("an",196,206,-1),arm=("abs",160,32,1)), hand="grip")
add_ex(19, "rear-delt-dumbbell-raise", "Rear Delt Dumbbell Raise", hand="db", hl=["uarm"], glow=("sh","el",.3,19),
    A=dict(hip=(142,110),t=-30,leg=("an",148,206,1),arm=("rel",2,58,1),head=-36), B=dict(hip=(142,110),t=-30,leg=("an",148,206,1),arm=("rel",-44,16,1),head=-36), bow=-0.2)
add_ex(20, "standing-barbell-shoulder-press", "Standing Barbell Shoulder Press", hand="bb", hr=10, hl=["uarm"], glow=("sh","el",.2,20),
    A=stand(arm=("rel",8,-12,-1)), B=stand(arm=("rel",2,-48,-1)))
add_ex(21, "lateral-raise", "Lateral Raise", hand="db", hl=["uarm"], glow=("sh","sh",0,20),
    A=stand(arm=("rel",4,56,-1)), B=stand(arm=("rel",44,6,-1)), bow=-0.25)
add_ex(22, "dumbbell-shrug", "Dumbbell Shrug", hand="db", hl=[], glow=("sh","head",.25,21), track="wr",
    A=stand(arm=("rel",4,58,-1)), B=stand(arm=("rel",4,58,-1),sh_dy=-10), bow=0)
add_ex(23, "standing-barbell-shrug", "Standing Barbell Shrug", hand="bb", hr=11, hl=[], glow=("sh","head",.25,21),
    A=stand(arm=("rel",6,58,-1)), B=stand(arm=("rel",6,58,-1),sh_dy=-10), bow=0)
add_ex(24, "wrist-curl", "Wrist Curl", hand="db", back=rect(110,162,100,9,4)+line(124,171,124,206,4)+line(198,171,198,206,4), hl=["farm"], glow=("el","wr",.5,16),
    A=dict(hip=(138,152),t=-64,leg=("an",204,206,-1),arm=("abs",208,150,-1),head=-70), B=dict(hip=(138,152),t=-64,leg=("an",204,206,-1),arm=("abs",208,130,-1),head=-70), bow=-0.3)
add_ex(25, "reverse-wrist-curl", "Reverse Wrist Curl", hand="bb", hr=9, back=rect(110,162,100,9,4)+line(124,171,124,206,4)+line(198,171,198,206,4), hl=["farm"], glow=("el","wr",.45,16),
    A=dict(hip=(138,152),t=-64,leg=("an",204,206,-1),arm=("abs",208,152,-1),head=-70), B=dict(hip=(138,152),t=-64,leg=("an",204,206,-1),arm=("abs",208,128,-1),head=-70), bow=-0.3)
rack = line(100,40,100,206,5,"#2a364b")
add_ex(26, "barbell-squat", "Barbell Squat", hand=None, back=rack, hl=["thigh"], glow=("hip","kn",.5,22), track="sh",
    A=dict(hip=(150,118),t=-90,leg=("an",150,206,-1),arm=("rel",-8,-2,1)), B=dict(hip=(118,164),t=-58,leg=("an",150,206,-1),arm=("rel",-8,-2,1)), front="<!--bar-->", bow=-0.15, swap=True)
add_ex(27, "leg-extension", "Leg Extension", back=tilt_pad((118,92),(118,160),16)+rect(112,160,76,10,4)+line(150,170,150,206,5), hl=["thigh"], glow=("hip","kn",.55,22), track="an",
    A=dict(hip=(136,158),t=-94,leg=("ang",-4,88),arm=("rel",24,36,1)), B=dict(hip=(136,158),t=-94,leg=("ang",-4,-8),arm=("rel",24,36,1)))
add_ex(28, "lying-leg-curl", "Lying Leg Curl", back=rect(90,138,190,10,5)+line(110,148,110,206,4)+line(262,148,262,206,4), hl=["shin","thigh"], glow=("hip","kn",.6,22), track="an", ground=206,
    A=dict(hip=(168,128),t=180,leg=("ang",0,0),arm=("abs",108,142,1)), B=dict(hip=(168,128),t=180,leg=("ang",0,-112),arm=("abs",108,142,1)), bow=0.25)
add_ex(29, "standing-calf-raise", "Standing Calf Raise", back=rect(120,196,56,10,3), hl=["shin"], glow=("kn","an",.55,18), track="an", ground=206,
    A=stand(hip=(150,110),leg=("an",150,196,1),arm=("rel",14,38,-1)), B=stand(hip=(150,96),leg=("an",150,182,1),ft=34,arm=("rel",14,38,-1)), bow=0)
add_ex(30, "seated-calf-raise", "Seated Calf Raise", back=rect(100,186,40,6,3), front=lambda A,B: rect(A["kn"][0]-22,A["kn"][1]-17,44,12,5,"#2a364b","#7d8da6")+line(A["kn"][0]+22,A["kn"][1]-11,A["kn"][0]+34,A["kn"][1]-11,3), hl=["shin"], glow=("kn","an",.55,18), track="an", ground=206,
    A=dict(hip=(120,150),t=-92,leg=("an",176,186,-1),arm=("rel",24,34,1)), B=dict(hip=(120,150),t=-92,leg=("an",176,178,-1),ft=34,arm=("rel",24,34,1)), bow=0)

if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for E in EX:
        svg = render(E)
        if E["slug"] == "barbell-squat":
            B, A = solve(E["A"]), solve(E["B"])
            bar = lambda J: f'<circle cx="{J["sh"][0]-5:.1f}" cy="{J["sh"][1]-6:.1f}" r="13" fill="#2a364b" stroke="#c4d0e0" stroke-width="2.5"/><circle cx="{J["sh"][0]-5:.1f}" cy="{J["sh"][1]-6:.1f}" r="5.5" fill="#c4d0e0"/>'
            svg = svg.replace("<!--bar-->", bar(A) + f'<g opacity=".35">{bar(B)}</g>')
        open(f'{out}/{E["i"]:02d}-{E["slug"]}.svg', "w").write(svg)
    print(len(EX), "written")

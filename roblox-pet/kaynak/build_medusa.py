"""Medusa - prosedürel Blender modeli. Kullanım: python build_medusa.py <klasor> [full|lite]
Tasarım birimi x SC = stud. İleri = -Y, yukarı = +Z."""
import sys, os, json
from ortak import *
OUT = os.path.abspath(sys.argv[1]); LITE = len(sys.argv) > 2 and sys.argv[2] == "lite"; os.makedirs(OUT, exist_ok=True)
random.seed(11); np.random.seed(11); bpy.ops.wm.read_factory_settings(use_empty=True); SC = .6
Q = lambda a, b: b if LITE else a
GR, GR_L, GR_D, GR_X = hx("2f8f3a"), hx("6fd04a"), hx("1a5a38"), hx("0e3325")
PU, PU_L, PU_D = hx("6a3aa8"), hx("9a68d8"), hx("3c1d70")
GO, GO_L, GO_D = hx("cf9a34"), hx("ffd978"), hx("86591a")
SK, SK_L, SK_D, TAN = hx("9f8fbe"), hx("cbbfe2"), hx("6f5c96"), hx("a08a4c")
RED, DARK, IVO = hx("8e1f2c"), hx("1c1030"), hx("fbf3dc")
G = {k: dict(v=[], f=[], c=[], w=[]) for k in ("Body", "Scales", "Snakes", "Gold", "GlowPink", "GlowEyes")}
def add(grp, vs, fs, col, w):
    g = G[grp]; o = len(g["v"]); vs = [V(x) for x in vs]
    for v in vs: g["v"].append(v); g["w"].append({w: 1.} if isinstance(w, str) else w(v) if callable(w) else w)
    for f in fs:
        c = sum((vs[i] for i in f), V())/len(f); n = V()
        for i in range(len(f)): n += vs[f[i]].cross(vs[f[(i+1) % len(f)]])
        n.normalize(); r = random.random(); g["f"].append([o+i for i in f]); g["c"].append([lin(col(c, n, vs[i], r) if callable(col) else col) for i in f])
def shade(b, l, d, a=.5): return lambda c, n, v, r: mix(mix(b, l, a*sm(-.1, .95, n.z)+.18*r), d, .55*sm(.1, -.9, n.z))
gold, purple, skinc = shade(GO, GO_L, GO_D, .55), shade(PU, PU_L, PU_D), shade(SK, SK_L, SK_D, .6)
BONES = {}
def B(n, h, t, par): BONES[n] = (V(h), V(t), par)
S = lambda p, s: (p[0]*s, p[1], p[2])

# ------------------------------------------------------------ genel yollar
def spline(P, n):
    P = [np.array(p, float) for p in P]; P = [2*P[0]-P[1]]+P+[2*P[-1]-P[-2]]; o = []
    for i in range(1, len(P)-2):
        for k in range(n):
            t = k/n; a, b, c, d = P[i-1:i+3]; o.append(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    return np.array(o+[P[-2]])
class Path:
    """Yay uzunluğu parametreli yol; paralel taşınan çerçeve (front = karın yönü)"""
    def __init__(s, pts, front, rad, n=8):
        s.p = spline(pts, n); s.L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(s.p, axis=0), axis=1))]); s.len = s.L[-1]
        r = spline([(x, 0, 0) for x in rad], n)[:, 0]; s.r = np.maximum(r, 0); s.T = np.gradient(s.p, axis=0); s.T /= np.linalg.norm(s.T, axis=1)[:, None]; f = np.array(front, float); s.F = []
        for t in s.T: f = f-t*(f@t); f /= np.linalg.norm(f); s.F.append(f)
        s.F = np.array(s.F)
    def at(s, u):
        i = lambda a: np.array([np.interp(u, s.L, a[:, k]) for k in range(3)]); t, f = i(s.T), i(s.F); t /= np.linalg.norm(t); f -= t*(f@t); f /= np.linalg.norm(f)
        return i(s.p), t, f, np.cross(t, f), float(np.interp(u, s.L, s.r))
    def surf(s, u, a, k=1., flat=(1, 1)):
        p, t, f, q, r = s.at(u); d = f*math.cos(a)*flat[1]+q*math.sin(a)*flat[0]; n = f*math.cos(a)/flat[1]+q*math.sin(a)/flat[0]; return V(p+d*r*k), V(n).normalized(), V(t)
def chainw(names, joints):
    """iki komşu kemik arasında yumuşak ağırlık"""
    def w(u):
        n = len(names)
        for i in range(n):
            if u <= joints[i+1] or i == n-1:
                h0 = (joints[i+1]-joints[i])*.45; r = {names[i]: 1.}
                if i+1 < n and joints[i+1]-u < h0: k = .5*(1-(joints[i+1]-u)/h0); r = {names[i]: 1-k, names[i+1]: k}
                if i and u-joints[i] < h0: k = .5*(1-(u-joints[i])/h0); r = {names[i]: 1-k, names[i-1]: k}
                return r
    return w
def skin_tube(grp, path, us, sides, col, w, flat=(1, 1), cap=True):
    vs, fs, ws = [], [], []
    for u in us:
        for k in range(sides): vs.append(path.surf(u, 2*math.pi*(k+.5)/sides, 1, flat)[0]); ws.append(w(u))
    for i in range(len(us)-1):
        for k in range(sides): fs.append([i*sides+k, i*sides+(k+1) % sides, (i+1)*sides+(k+1) % sides, (i+1)*sides+k])
    if cap: fs += [list(range(sides))[::-1], [(len(us)-1)*sides+k for k in range(sides)]]
    # yön düzelt
    a, b, c = vs[fs[0][0]], vs[fs[0][1]], vs[fs[0][2]]
    if (b-a).cross(c-b).dot((a+c)/2-V(path.at((us[0]+us[1])/2)[0])) < 0: fs = [f[::-1] for f in fs]
    it = iter(ws); add(grp, vs, fs, col, lambda v: next(it))
def scale(grp, p, n, d, l, wd, h, col, w, lift=.0):
    """Bindirmeli elmas pul: d yönüne bakar, ucu hafif kalkık"""
    n = n.normalized(); d = (d-n*d.dot(n)).normalized(); s = n.cross(d); tip = p+d*l*.62+n*(h*.7+lift)
    vs = [p-d*l*.38-n*h*.35, p+s*wd*.5-n*h*.1, tip, p-s*wd*.5-n*h*.1, p+n*h]
    fs = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]
    if (vs[1]-vs[0]).cross(vs[4]-vs[1]).dot(n) < 0: fs = [f[::-1] for f in fs]
    add(grp, vs, fs, col, w)

# ------------------------------------------------------------ KUYRUK
TP = [(0, 0, 3.62), (0, .1, 3.0), (-.15, .55, 2.38), (-.75, .98, 1.88), (-1.35, .5, 1.62), (-1.32, -.42, 1.56), (-.65, -1.12, 1.52), (.35, -1.2, 1.47), (1.15, -.76, 1.4), (1.46, .1, 1.28), (1.16, .98, 1.08), (.3, 1.56, .84), (-.8, 1.52, .66),
      (-1.66, .82, .6), (-1.88, -.25, .58), (-1.38, -1.28, .56), (-.3, -1.76, .54), (.88, -1.62, .5), (1.8, -.92, .43), (2.18, .1, .35), (2.02, 1.15, .27), (1.45, 1.95, .2), (.75, 2.35, .24), (.2, 2.4, .5)]
TR = [.47, .47, .5, .54, .56, .56, .56, .56, .56, .56, .56, .56, .56, .56, .56, .55, .53, .49, .42, .34, .26, .18, .1, .015]
tail = Path(TP, (0, -1, 0), TR)
for i, t in enumerate(tail.T):   # karın sarmalda hep yere baksın
    k = sm(1.2, 3.6, tail.L[i]); f = tail.F[i]*(1-k)+(np.array([0, 0, -1.])+t*t[2])*k; f -= t*(f@t); tail.F[i] = f/np.linalg.norm(f)
NT = 18; TJ = [tail.len*(i/NT) for i in range(NT+1)]; TN = [f"Tail{i+1:02d}" for i in range(NT)]
B("Root", (0, 0, 0), (0, 0, .5), None)
for i in range(NT): B(TN[i], tail.at(TJ[i])[0], tail.at(TJ[i+1])[0], TN[i-1] if i else "Root")
tw = chainw(TN, TJ); usT = np.linspace(0, tail.len, Q(74, 48))
def tailcol(c, n, v, r):
    u = tail.L[np.argmin(((tail.p-np.array(c))**2).sum(1))]; f = tail.at(u)[2]
    return mix(TAN, hx("c9b878"), .4*r) if n.dot(V(f)) > .62 else shade(GR, GR_L, GR_X, .25)(c, n, v, r)
skin_tube("Body", tail, usT, Q(11, 8), tailcol, tw)
rows = Q(66, 42); per = Q(6, 5)
for i in range(rows):
    u = .55+(tail.len-1.1)*(i+.5)/rows; r = tail.at(u)[4]
    for k in range(per):
        a = math.pi*(.36+1.28*(k+.5*(i % 2)+.25)/per)
        p, n, t = tail.surf(u+random.uniform(-.03, .03), a); q = random.random(); big = 1+(.25 if q > .72 else 0)
        c = shade(PU, PU_L, PU_D, .4) if q > .72 else shade(mix(GR, GR_D, random.random()*.8), GR_L, GR_X, .35); scale("Scales", p+n*.012, n, t, .5*r/.56*big, .4*r/.56*big, .055, c, tw(u))
for i, u in enumerate(np.linspace(1.6, tail.len*.86, 17)):   # sırt yüzgeçleri: mor ve altın
    p, n, t = tail.surf(u, math.pi+(.5 if i % 2 else -.45)*(1 if i % 3 else .3)); d = (t*.9+n*.55).normalized(); s = n.cross(t).normalized(); L = .55*(tail.at(u)[4]/.56)
    vs = [p-n*.05, p+d*L*.45+s*L*.24, p+d*L*1.25, p+d*L*.45-s*L*.24, p+d*L*.45+n.cross(s).cross(s)*0+(n*.09-t*.06)*1, p+d*L*.45-n*.05+t*.05]
    add("Gold" if i % 3 == 0 else "Scales", *fix(vs, [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [1, 0, 5], [2, 1, 5], [3, 2, 5], [0, 3, 5]]), gold if i % 3 == 0 else purple, tw(u))

# ------------------------------------------------------------ GÖVDE
B("Hips", (0, 0, 3.55), (0, 0, 3.95), "Root"); B("Spine", (0, 0, 3.95), (0, 0, 4.45), "Hips"); B("Chest", (0, 0, 4.45), (0, .02, 5.2), "Spine"); B("Neck", (0, .02, 5.2), (0, .02, 5.6), "Chest"); B("Head", (0, .02, 5.6), (0, .02, 6.5), "Neck")
torso = Path([(0, 0, 3.4), (0, 0, 3.75), (0, 0, 4.1), (0, -.02, 4.5), (0, -.02, 4.85), (0, .02, 5.1), (0, .02, 5.28)], (0, -1, 0), [.5, .5, .5, .6, .7, .62, .28]); FL = (1.03, .66)
ow = chainw(["Hips", "Spine", "Chest"], [0, .5, 1.02, torso.len]); skin_tube("Body", torso, np.linspace(0, torso.len, Q(11, 8)), 12, shade(PU_D, PU, PU_D, .4), ow, FL)
for i in range(Q(9, 7)):
    u = .42+1.3*i/Q(9, 7); m = Q(15, 11)
    for k in range(m):
        p, n, t = torso.surf(u, 2*math.pi*(k+.5*(i % 2))/m, 1.0, FL)
        if (n.y < -.55 and abs(p.x) < .2) or p.z > 5.0: continue
        scale("Scales", p, n, V((0, 0, -1)), .34, .3, .05, purple, ow(u), .02)
def ptplate(grp, pts, th, col, w, rim=0., rimgrp="Gold", ridge=.0, back=True):
    """3B noktalardan levha; rim > 0 ise altın kenarlık. pts: [(p, normal)]"""
    P = [V(p) for p, _ in pts]; N = [V(n).normalized() for _, n in pts]; c = sum(P, V())/len(P); cn = sum(N, V()).normalized(); m = len(P)
    inn = [p+(c-p).normalized()*min(rim or .02, (c-p).length*.5) for p in P]
    A = [p for p in P]+[p+n*th for p, n in zip(P, N)]+[p+n*th for p, n in zip(inn, N)]; ring = [[i, (i+1) % m, m+(i+1) % m, m+i] for i in range(m)]+[[m+i, m+(i+1) % m, 2*m+(i+1) % m, 2*m+i] for i in range(m)]+([list(range(m))[::-1]] if back else [])
    I = [p+n*th*.65 for p, n in zip(inn, N)]+[c+cn*(th*.65+ridge)]; fan = [[i, (i+1) % m, m] for i in range(m)]
    a, b, d = I[0], I[1], I[m]; fl = (b-a).cross(d-b).dot(cn) < 0
    if fl: ring = [f[::-1] for f in ring]; fan = [f[::-1] for f in fan]
    add(rimgrp if rim else grp, A, ring, gold if rim else col, w); add(grp, I, fan, col, w)
# göğüs zırhı
def tf(x, z, k=1.06):
    u = z-3.4; hw = float(np.interp(u, torso.L, torso.r))*FL[0]; a = math.asin(max(-1, min(1, x/hw))); p, n, _ = torso.surf(min(u, 1.75), a, k, FL); n.z = 0; return (V((x, min(p.y, -.34)-.035, z)), n)
front = [(-.44, 5.12), (-.15, 5.14), (.15, 5.14), (.44, 5.12), (.47, 4.72), (.36, 4.3), (.2, 3.85), (0, 3.62), (-.2, 3.85), (-.36, 4.3), (-.47, 4.72)]
ptplate("Body", [tf(x, z) for x, z in front], .07, purple, "Chest", .065, ridge=.05)
gc = V((0, -.6, 4.76)); fn = V((0, -1, .02)).normalized(); hexg = lambda a, b: [(0, b), (-a, b*.5), (-a, -b*.5), (0, -b), (a, -b*.5), (a, b*.5)]
add("Gold", *torus(gc, fn, .225, .04, Q(14, 10), Q(5, 4)), gold, "Chest"); PINK = lambda c, n, v, r: mix(hx("ff6ae6"), hx("ffd6fb"), .25+.6*r)
add("GlowPink", *gem(gc+V((0, .02, 0)), fn, hexg(.15, .21), .1), PINK, "Chest")
# boyun, gerdanlık
def lathe(grp, prof, n, col, w, cen=(0, .02), fl=1., rot=0.):
    vs = [(cen[0]+r*math.sin(2*math.pi*(k+rot)/n), cen[1]-r*fl*math.cos(2*math.pi*(k+rot)/n), z) for r, z in prof for k in range(n)]; m = len(prof)
    add(grp, *fix(vs, [[i*n+k, i*n+(k+1) % n, (i+1)*n+(k+1) % n, (i+1)*n+k] for i in range(m-1) for k in range(n)]+[list(range(n)), [(m-1)*n+k for k in range(n)]]), col, w)
lathe("Body", [(.3, 5.15), (.27, 5.3), (.26, 5.52)], 10, purple, "Neck"); lathe("Gold", [(.24, 5.5), (.3, 5.5), (.3, 5.57), (.24, 5.6)], 10, gold, "Neck"); lathe("Gold", [(.28, 5.36), (.36, 5.33), (.62, 5.17), (.6, 5.09), (.3, 5.1)], 10, gold, "Chest", fl=.78)
lathe("Body", [(.17, 5.4), (.15, 5.75)], 8, skinc, "Neck")
# kemer + etek
lathe("Gold", [(.5, 3.52), (.6, 3.54), (.63, 3.64), (.6, 3.74), (.5, 3.76)], 14, gold, "Hips", (0, 0), .74)
add("Gold", *plate((0, -.46, 3.62), (0, -1, 0), [(-.3, 0), (-.14, -.13), (0, -.2), (.14, -.13), (.3, 0), (.14, .15), (0, .22), (-.14, .15)], .09, .75), gold, "Hips")
for x, a, b in ((0, .11, .19), (-.13, .055, .15), (.13, .055, .15)): add("GlowPink", *gem((x, -.56, 3.6+abs(x)*.7), (x*.8, -1, 0), [(0, b), (-a, b*.2), (-a*.6, -b*.7), (0, -b), (a*.6, -b*.7), (a, b*.2)], .08), PINK, "Hips")
SKIRT = []
for lay, (n, L, off) in enumerate(((9, 1.05, .5), (9, 1.25, 0))):
    for k in range(n):
        a = 2*math.pi*(k+off)/n; o = V((math.sin(a), -math.cos(a), 0)); s = V((math.cos(a), math.sin(a), 0)); L2 = L*(1.22 if lay and k == 0 else 1.); r0 = V((o.x*.53, o.y*.4, 3.56)); wd = .2; pts = []
        fall = lambda t: r0+o*(.05+.03*lay+.36*t**1.3)+V((0, 0, -L2*t))
        for t, x in ((0, -.75), (.35, -1.05), (.68, -.8), (1, 0), (.68, .8), (.35, 1.05), (0, .75)): pts.append((fall(t)+s*x*wd, o+V((0, 0, .3))))
        bn = "Skirt%d" % (round(a/(2*math.pi)*6) % 6); SKIRT.append(bn); ptplate("Body", pts, .035, purple, bn, .035, ridge=.04)
for k in range(6): a = 2*math.pi*k/6; o = V((math.sin(a)*.55, -math.cos(a)*.42, 0)); B(f"Skirt{k}", o+V((0, 0, 3.56)), o*1.6+V((0, 0, 2.6)), "Hips")

# ------------------------------------------------------------ KAFA
def head_sdf(p):
    p = mir(p); d = ell(p, (0, .05, 6.17), (.37, .42, .42)); d = smin(d, ell(p, (0, -.09, 5.92), (.275, .315, .36)), .08); d = smin(d, ell(p, (0, -.26, 5.63), (.1, .1, .075)), .07)
    d = smin(d, ell(p, (.185, -.25, 5.96), (.11, .11, .075)), .05); d = smin(d, cone(p, (0, -.36, 6.12), (0, -.455, 5.905), .032, .052), .035); d = smin(d, cone(p, (.05, -.375, 6.17), (.25, -.27, 6.2), .035, .03), .04)
    d = smax(d, -ell(p, (.145, -.435, 6.075), (.095, .075, .05)), .03); return smin(d, ell(p, (0, -.37, 5.765), (.085, .04, .045)), .03)
hv, hf = decimated(head_sdf, (-.45, -.6, 5.45), (.45, .55, 6.7), .0125, Q(900, 420), relax=lambda P: .2)
def face(c, n, v, r): x = mix(skinc(c, n, v, r*.5), SK_L, .3*sm(.1, -.45, c.y)); return mix(x, SK_D, .35) if abs(abs(c.x)-.15) < .1 and abs(c.z-6.08) < .06 and c.y < -.25 else x
add("Body", hv, hf, face, "Head")
for s in (1, -1):
    p, n = project(head_sdf, S((.15, -.4, 6.07), s)); n = V((.3*s, -1, .02)).normalized(); al = [(-.1, -.022), (-.04, -.045), (.05, -.03), (.115, .03), (.04, .045), (-.05, .032)]; al = [(x*s, y) for x, y in al][::s]; p = V((.155*s, p.y-.012, 6.075))
    add("Body", *plate(p, n, [(x*1.28, y*1.45) for x, y in al], .012, .9, sink=.05), DARK, "Head"); add("GlowEyes", *gem(p+n*.012, n, al, .022), hx("ffe23a"), "Head"); add("Body", *plate(p+n*.033, n, [(0, .037), (-.011, 0), (0, -.037), (.011, 0)], .008, .6, sink=.004), DARK, "Head")
    bp = [project(head_sdf, S(q, s), .008)[0] for q in ((.05, -.42, 6.145), (.13, -.4, 6.2), (.22, -.33, 6.25), (.3, -.24, 6.235))]; add("Body", *tube(bp, [.022, .028, .022, 0], 4), DARK, "Head")
    ex = V(S((.345, -.06, 5.86), s)); add("Gold", *tube([ex+V((0, 0, .14)), ex+V((.02*s, 0, .02))], [.02, .035], 5, tip=False), gold, "Earring"+("L" if s > 0 else "R")); add("GlowPink", *crystal(ex+V((.02*s, 0, .03)), ex+V((.03*s, 0, -.32)), .075, .5, .8), PINK, "Earring"+("L" if s > 0 else "R")); B("Earring"+("L" if s > 0 else "R"), ex+V((0, 0, .14)), ex+V((.03*s, 0, -.3)), "Head")
lp = lambda q: project(head_sdf, q, .004)
for up, zz in ((1, 5.785), (-1, 5.745)):
    c, n = lp((0, -.42, zz)); add("Body", *plate(c, (0, -1, .15*up), [(-.095, .006*up), (-.045, .026*up), (0, .016*up if up > 0 else -.03), (.045, .026*up), (.095, .006*up), (0, -.008*up)][::up], .016, .7, sink=.04), hx("6d2f63") if up > 0 else hx("8d4480"), "Head")
# taç
lathe("Gold", [(.38, 6.3), (.43, 6.3), (.445, 6.36), (.43, 6.42), (.38, 6.42)], 14, gold, "Head", (0, .03), 1.08)
for lay in (0, 1):
    for k in range(9-lay):
        a = (k-(8-lay)/2)*.36; o = V((math.sin(a), -math.cos(a)*1.08, 0)); s = V((math.cos(a), math.sin(a), 0)); b = V((0, .03, 6.38))+o*(.41 if lay else .39); H = (.74-.045*abs(k-(8-lay)/2)**1.5)*(.72 if lay else 1); w = .092; up = V((0, 0, 1))+o*(.2 if lay else .34)
        ptplate("Gold", [(b+up*H*t+s*x*w, o) for t, x in ((0, -.7), (.45, -1.05), (.75, -.7), (1, 0), (.75, .7), (.45, 1.05), (0, .7))], .02, gold, "Head", ridge=.03)
add("Gold", *plate((0, -.44, 6.47), (0, -1, .1), hexg(.125, .17), .05, .8), gold, "Head"); add("GlowPink", *gem((0, -.49, 6.47), (0, -1, .1), hexg(.09, .13), .07), hx("fff2ff"), "Head")
# arka saç tutamları
for i in range(7):
    a = math.radians(-78+26*i); o = V((math.sin(a), math.cos(a), 0)); b = V((0, .05, 6.25))+o*.3
    add("Snakes", *tube([b, b+o*.2+V((0, 0, -.35)), b+o*.24+V((0, 0, -.85)), b+o*.16+V((0, 0, -1.35-.1*(i % 2)))], [.15, .17, .13, 0], 5), shade(GR_D, GR, GR_X, .5), "HairBack")
B("HairBack", (0, .3, 6.2), (0, .55, 5.2), "Head"); lathe("Snakes", [(.39, 6.32), (.41, 6.5), (.3, 6.72), (.12, 6.82)], 10, shade(GR_D, GR, GR_X, .4), "Head", (0, .06), 1.05)

# ------------------------------------------------------------ YILANLAR   (baş konumu, bakış yönü, sarkma)
SN = [((-.25, -.55, 8.32), (-.45, -1, .0), .1), ((.75, -.3, 8.2), (.05, -1, -.15), .12), ((-.02, -1.0, 7.78), (-.1, -1, -.12), .0), ((1.75, -.2, 7.86), (.15, -1, -.1), -.15), ((1.62, -.75, 7.3), (.1, -1, -.1), -.25), ((-.85, -.8, 7.9), (-.45, -1, -.05), .0), ((-1.45, -.15, 8.05), (-.9, -.6, .0), .05),
      ((-1.65, -.5, 7.55), (-.8, -.75, -.1), -.1), ((-2.1, -.05, 7.15), (-1, -.4, -.05), -.2), ((-2.15, -.4, 6.25), (-1, -.5, -.05), .2), ((-1.6, -.8, 5.85), (-.8, -.8, -.05), .28), ((2.15, -.2, 6.5), (.55, -.9, -.05), .2), ((1.75, -.7, 5.95), (.35, -1, -.1), .3), ((1.95, .1, 7.05), (.8, -.7, 0), -.15)]
META = dict(tail=TN, snakes=[], sc=SC, tj=TJ)
sng = lambda c, n, v, r: mix(mix(GR, GR_L, .75*sm(-.1, .9, n.z)+.12*r), GR_X, .75*sm(.0, -.85, n.z))
for si, (h, d, sag) in enumerate(SN):
    h, d = V(h), V(d).normalized(); c = V((0, .05, 6.45)); o = h-c; hz = V((o.x, o.y*.3, max(0, o.z)*.75+.12)).normalized(); b = c+V((hz.x*.34, hz.y*.3+.08, hz.z*.28)); up = V((0, 0, 1)); L = o.length
    n0 = h-d*.12-up*.05; n1 = h-d*.12+(-up*.42 if sag <= .2 else up*.34); n1 = n1-V((o.x, 0, 0)).normalized()*.12
    path = Path([b, b+hz*.42*L/1.8+up*(sag*.8+.05), b.lerp(n1, .62)+up*sag*1.1+V((0, -.08, 0)), n1, n0], (0, 0, -1) if abs(hz.z) < .8 else (0, -1, 0), [.2, .185, .165, .145, .125], 4)
    nm = [f"Snake{si+1:02d}_{x}" for x in ("1", "2", "3")]; J = [path.len*x for x in (0, .36, .7, 1)]
    for i in range(3): B(nm[i], path.at(J[i])[0], path.at(J[i+1])[0], nm[i-1] if i else "Head")
    sw = chainw(nm, J); us = np.linspace(0, path.len, Q(11, 8)); ns = Q(7, 6)
    # halka halka koyu/açık bant
    skin_tube("Snakes", path, us, ns, lambda c, n, v, r, P=path: mix(sng(c, n, v, r), GR_D, .5 if int(P.L[np.argmin(((P.p-np.array(c))**2).sum(1))]/P.len*(len(us)-1)) % 3 == 2 else 0), sw)
    r = d.cross(up).normalized(); u = r.cross(d).normalized(); H, JW = f"Snake{si+1:02d}_Head", f"Snake{si+1:02d}_Jaw"; B(H, n0, h+d*.4, nm[-1]); hin = h+d*.0-u*.04; B(JW, hin, hin+d*.35, H); at = lambda f, x, y: h+d*f+r*x+u*y
    vs = []; ps = 7
    for f, w, t in ((-.17, .115, .1), (0, .2, .15), (.16, .185, .135), (.34, .12, .095), (.46, .06, .05)): vs += [at(f, x*w, y*t-.0) for x, y in ((-1, -.12), (-.8, .6), (-.35, 1), (.35, 1), (.8, .6), (1, -.12), (0, -.05))]
    fs = [[i*ps+k, i*ps+(k+1) % ps, (i+1)*ps+(k+1) % ps, (i+1)*ps+k] for i in range(4) for k in range(ps)]+[list(range(ps)), [4*ps+k for k in range(ps)]]
    add("Snakes", *fix(vs, fs), lambda c, n, v, r, u=u, h=h, d=d: RED if n.dot(u) < -.7 and (c-h).dot(d) > -.02 else sng(c, n, v, r), H)
    vs = []; rest = math.radians(24); jd = d*math.cos(rest)-u*math.sin(rest); ju = u*math.cos(rest)+d*math.sin(rest); aj = lambda f, x, y: hin+jd*f+r*x+ju*y
    for f, w, t in ((-.08, .13, .07), (.06, .165, .075), (.24, .13, .06), (.41, .05, .035)): vs += [aj(f, x*w, y*t) for x, y in ((-1, .15), (0, -.05), (1, .15), (.6, -1), (-.6, -1))]
    fs = [[i*5+k, i*5+(k+1) % 5, (i+1)*5+(k+1) % 5, (i+1)*5+k] for i in range(3) for k in range(5)]+[list(range(5)), [15+k for k in range(5)]]
    add("Snakes", *fix(vs, fs), lambda c, n, v, r, ju=ju: RED if n.dot(ju) > .6 else mix(sng(c, n, v, r), GR_D, .3), JW)
    for x in (-1, 1):
        b0 = at(.37, x*.07, .0); add("Snakes", *tube([b0+u*.03, b0-u*.17-d*.03], [.03, 0], 4), IVO, H); b0 = aj(.33, x*.055, .0); add("Snakes", *tube([b0-ju*.01, b0+ju*.09], [.018, 0], 4), IVO, JW)
        en = (r*x*.8+u*.65+d*.15).normalized(); add("GlowEyes", *gem(at(.13, x*.155, .1), en, [(-.055*x, -.0), (0, -.032), (.06*x, 0), (0, .032)], .02, d), hx("f6ff3c"), H)
        if not LITE: t0 = aj(.36, 0, .02); add("Snakes", *tube([t0, t0+jd*.13+r*x*.004, t0+jd*.23+r*x*.05+ju*.03], [.012, .011, 0], 3), hx("e0314a"), JW)
    META["snakes"].append(dict(bones=nm+[H], jaw=JW, right=list(r), dir=list(d)))

# ------------------------------------------------------------ KOLLAR
ptsA = [(.62, .0, 5.03), (.98, .02, 4.93), (1.16, .08, 4.62), (1.24, .1, 4.28), (1.4, -.18, 4.06), (1.62, -.46, 3.9)]
for s, L in ((1, "L"), (-1, "R")):
    arm = Path([S(p, s) for p in ptsA], (0, -1, 0), [.24, .25, .22, .175, .17, .12]); ue = arm.L[24]; us0 = arm.L[6]; nb = ["Clavicle"+L, "UpperArm"+L, "LowerArm"+L]
    B(nb[0], S((.2, .02, 5.05), s), arm.at(us0)[0], "Chest"); B(nb[1], arm.at(us0)[0], arm.at(ue)[0], nb[0]); B(nb[2], arm.at(ue)[0], S(ptsA[-1], s), nb[1]); aw = chainw(nb, [0, us0, ue, arm.len])
    skin_tube("Body", arm, np.linspace(0, arm.len, Q(13, 9)), 8, shade(PU_D, PU, PU_D, .4), aw)
    for i in range(Q(10, 7)):
        u = .5+(arm.len-1.0)*i/Q(9, 6)
        for k in range(Q(7, 6)): p, n, t = arm.surf(u, 2*math.pi*(k+.5*(i % 2))/Q(7, 6)); scale("Scales", p, n, t, .26, .2, .035, purple, aw(u), .03)
    # omuzluk katmanları
    for j, (dd, ln, wd) in enumerate((((.0, 0, .17), .62, .3), ((.12, 0, .05), .56, .26), ((.2, 0, -.08), .48, .22))):
        c0 = V(S((.62+dd[0], 0, 5.27+dd[2]), s)); o = V((s*.86, 0, -.36-.18*j)).normalized(); n = V((s*.42+s*.12*j, 0, .9)).normalized(); q = n.cross(o)
        ptplate("Gold", [(c0+o*ln*t+q*x*wd-n*(abs(x)*.13), n+q*x*.7) for t, x in ((0, -.7), (.35, -1.1), (.75, -.7), (1, 0), (.75, .7), (.35, 1.1), (0, .7))], .04, gold, nb[0] if j == 0 else nb[1], ridge=.07)
    for q in (.42, .52): p, t, *_ = arm.at(arm.len*q); add("Gold", *torus(p, t, .22, .03, 9, 4), gold, nb[1])
    w0, t, *_ = arm.at(arm.len-.42); w1 = V(S(ptsA[-1], s)); w0 = V(w0); t = (w1-w0).normalized(); hd = V((s*.8, -.6, -.05)).normalized(); HB = "Hand"+L
    add("Gold", *tube([w0, w0.lerp(w1, .12), w0.lerp(w1, .55), w1, w1+t*.06], [.2, .235, .19, .175, .15], 8, tip=False), gold, nb[2])
    fo = (V((s*.35, .55, .75))-t*V((s*.35, .55, .75)).dot(t)).normalized(); m0 = w0.lerp(w1, .35)+fo*.16; side = t.cross(fo)
    ptplate("Body", [(m0+x*side*0+(-t*a+fo*b), side) for a, b, x in ((-.12, 0, 0), (.0, .28, 0), (.28, .62, 0), (.3, .3, 0), (.2, 0, 0))], .035, purple, nb[2], .035)
    g = w0.lerp(w1, .6); gn = (V((0, -.75, .65))-t*V((0, -.75, .65)).dot(t)).normalized(); add("GlowPink", *gem(g+gn*.17, gn, hexg(.085, .12), .09, t), PINK, nb[2])
    # el: avuç yukarı
    up = V((0, 0, 1)); up = (up-hd*up.dot(hd)).normalized(); si = hd.cross(up); pm = w1+hd*.2; B(HB, w1, w1+hd*.35, nb[2]); B("Fingers"+L, w1+hd*.34, w1+hd*.6, HB)
    vs = [w1+hd*a+si*x*b+up*y*.05 for a, b in ((0, .085), (.2, .145), (.36, .14)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; add("Body", *fix(vs, [[i*4+k, i*4+(k+1) % 4, (i+1)*4+(k+1) % 4, (i+1)*4+k] for i in (0, 1) for k in range(4)]+[[0, 1, 2, 3], [8, 9, 10, 11]]), skinc, HB)
    for k in range(4):
        x = (k-1.5)*.076; b = w1+hd*.34+si*x; ln = (.9, 1.05, 1, .8)[k]; e = b+hd*.17*ln+si*x*.35+up*.04; t2 = e+hd*.08*ln+up*.13*ln; add("Body", *tube([b-hd*.03, e, t2], [.04, .036, .03], 5, tip=False), skinc, "Fingers"+L); add("Gold", *tube([e.lerp(t2, .55), t2+up*.02, t2+up*.22-hd*.02], [.042, .036, 0], 5), gold, "Fingers"+L)
    b = w1+hd*.12-si*s*.11; e = b+hd*.1-si*s*.13+up*.05; t2 = e+up*.13+hd*.04; add("Body", *tube([b, e, t2], [.045, .038, .032], 5, tip=False), skinc, HB); add("Gold", *tube([e.lerp(t2, .55), t2+up*.02, t2+up*.18], [.042, .036, 0], 5), gold, HB)

for n, h, p in (("FX_Eyes", (0, -.5, 6.08), "Head"), ("FX_Gem", (0, -.72, 4.76), "Chest"), ("FX_HandL", (1.95, -.7, 4.2), "HandL"), ("FX_HandR", (-1.95, -.7, 4.2), "HandR")): B(n, h, V(h)+V((0, 0, .2)), p)
META["belly"] = [list(tail.at((TJ[i]+TJ[i+1])/2)[2]) for i in range(NT)]; META["rad"] = [tail.at(u)[4] for u in TJ]
# ------------------------------------------------------------ Blender nesneleri
arm = bpy.data.armatures.new("MedusaRig"); rig = bpy.data.objects.new("MedusaRig", arm); bpy.context.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
for n, (h, t, p) in BONES.items(): e = arm.edit_bones.new(n); e.head, e.tail = V(h)*SC, V(t)*SC
for n, (h, t, p) in BONES.items():
    if p: arm.edit_bones[n].parent = arm.edit_bones[p]
bpy.ops.object.mode_set(mode="OBJECT"); rig["meta"] = json.dumps(META); tot = {}
for k, g in G.items():
    me = bpy.data.meshes.new(k); me.from_pydata([v*SC for v in g["v"]], [], g["f"]); ob = bpy.data.objects.new(k, me); bpy.context.collection.objects.link(ob); at = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER"); at.data.foreach_set("color", [y for cs in g["c"] for c in cs for y in (*c, 1.)])
    for vi, w in enumerate(g["w"]):
        for n, x in w.items(): assert n in BONES, n; (ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)).add([vi], x, "REPLACE")
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces); bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges); bm.to_mesh(me); bm.free(); me.validate()
    for p in me.polygons: p.use_smooth = False
    ob.parent = rig; ob.modifiers.new("Armature", "ARMATURE").object = rig; tot[k] = len(me.polygons)
print("TRIS", tot, sum(tot.values()), "kemik", len(BONES)); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "stage1.blend"))

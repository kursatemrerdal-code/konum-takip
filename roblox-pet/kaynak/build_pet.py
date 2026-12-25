"""Aetherial Essence Sentinel - prosedürel Blender modeli (bpy 5.x / numpy / scikit-image).
Kullanım: python build_pet.py <cikti_klasoru> [full|lite]
Koordinat: birim = 1 stud, ileri = -Y, yukarı = +Z."""
import bpy, bmesh, sys, math, os, random
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion
from skimage.measure import marching_cubes

OUT = os.path.abspath(sys.argv[1]); LITE = len(sys.argv) > 2 and sys.argv[2] == "lite"
os.makedirs(OUT, exist_ok=True)
random.seed(7); np.random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
def Q(full, lite): return lite if LITE else full

# ---------------------------------------------------------------- renkler (sRGB hex)
def hx(h): return np.array([int(h[i:i+2], 16)/255 for i in (0, 2, 4)])
def lin(c): c = np.clip(c, 0, 1); return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
LAV, LAV_L, LAV_D, DEEP = hx("9a80cf"), hx("c9b2f0"), hx("6a4fa3"), hx("35205f")
ICE, SKY, PINK, VIO = hx("d6ecfb"), hx("8cc4f5"), hx("d59af0"), hx("8a3fe0")
GOLD, GOLD_L, GOLD_D = hx("d2a03c"), hx("ffdc7e"), hx("8a5f1e")
CYAN, CYAN_L, CYAN_D = hx("00e1ff"), hx("d8fdff"), hx("1590c8")
mix = lambda a, b, t: a*(1-t)+b*t
sm = lambda a, b, x: float(np.clip((x-a)/(b-a), 0, 1))**2*(3-2*float(np.clip((x-a)/(b-a), 0, 1)))

# ---------------------------------------------------------------- SDF gövde
def ell(p, c, r):
    q = (p-np.array(c)); r = np.array(r)
    k0 = np.linalg.norm(q/r, axis=-1); k1 = np.linalg.norm(q/r**2, axis=-1)+1e-9
    return k0*(k0-1)/k1
def cone(p, a, b, ra, rb):
    a, b = np.array(a, float), np.array(b, float); ba = b-a
    h = np.clip(((p-a)@ba)/(ba@ba), 0, 1)
    return np.linalg.norm(p-a-h[..., None]*ba, axis=-1)-(ra+(rb-ra)*h)
def smin(a, b, k): h = np.clip(.5+.5*(b-a)/k, 0, 1); return b*(1-h)+a*h-k*h*(1-h)
def smax(a, b, k): return -smin(-a, -b, k)
def mir(p): q = np.array(p, float); q[..., 0] = np.abs(q[..., 0]); return q

def body_sdf(p):
    p = mir(p)
    d = ell(p, (0, -.86, 1.62), (.5, .62, .6))
    d = smin(d, ell(p, (0, -.2, 1.57), (.49, .75, .48)), .2)
    d = smin(d, ell(p, (0, .72, 1.68), (.4, .52, .39)), .2)
    d = smin(d, cone(p, (0, -.92, 1.9), (0, -1.3, 2.62), .4, .25), .16)
    d = smin(d, ell(p, (.35, -.84, 1.5), (.25, .33, .5)), .07)
    d = smin(d, cone(p, (.4, -.84, 1.2), (.4, -.76, .8), .21, .155), .1)
    d = smin(d, cone(p, (.4, -.76, .8), (.39, -.83, .2), .155, .125), .05)
    d = smin(d, ell(p, (.34, .84, 1.44), (.24, .4, .47)), .07)
    d = smin(d, cone(p, (.4, .78, 1.2), (.41, .72, .98), .28, .19), .08)
    d = smin(d, cone(p, (.41, .74, .98), (.4, 1.3, .68), .18, .115), .07)
    d = smin(d, cone(p, (.4, 1.3, .68), (.39, 1.28, .2), .12, .115), .04)
    return d
def head_sdf(p):
    p = mir(p)
    d = ell(p, (0, -1.47, 2.78), (.35, .4, .33))
    d = smin(d, cone(p, (0, -1.6, 2.66), (0, -2.02, 2.51), .27, .135), .1)
    d = smin(d, cone(p, (.05, -1.5, 2.45), (.03, -1.98, 2.36), .2, .085), .06)
    d = smin(d, ell(p, (.085, -1.98, 2.44), (.11, .13, .1)), .05)
    d = smin(d, ell(p, (.24, -1.52, 2.6), (.165, .24, .19)), .08)
    d = smin(d, cone(p, (.07, -1.88, 2.8), (.3, -1.66, 2.93), .055, .07), .06)
    d = smin(d, cone(p, (0, -1.75, 2.8), (0, -2.05, 2.58), .1, .06), .05)
    d = smax(d, -ell(p, (.235, -1.92, 2.73), (.13, .1, .075)), .04)
    return d
def paw_sdf(p):  # yerel: ileri -Y, merkez x=0
    d = smin(ell(p, (0, .05, .1), (.16, .19, .14)), cone(p, (0, .12, .2), (0, .1, .34), .12, .12), .08)
    for x, y in ((-.125, -.09), (-.045, -.15), (.045, -.15), (.125, -.09)):
        d = smin(d, cone(p, (x*.8, y+.13, .12), (x, y, .062), .06, .06), .025)
    return smax(d, -p[..., 2], .01)
def mc(f, lo, hi, step):
    ax = [np.arange(l, h+step, step) for l, h in zip(lo, hi)]
    g = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    v, fc, _, _ = marching_cubes(f(g), 0, spacing=(step,)*3)
    return v+np.array([a[0] for a in ax]), fc[:, ::-1]
def decimated(f, lo, hi, step, tris, sym=True, relax=lambda P: .45):
    v, fc = mc(f, lo, hi, step)
    me = bpy.data.meshes.new("t"); me.from_pydata(v.tolist(), [], fc.tolist()); me.validate()
    ob = bpy.data.objects.new("t", me); bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("d", "DECIMATE"); m.ratio = tris/len(fc); m.use_symmetry = sym; m.symmetry_axis = "X"
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    bm = bmesh.new(); bm.from_mesh(e); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    # yüzleri düzgün kristal fasetlere dağıt: teğetsel gevşetme + SDF'ye geri oturtma + kenar çevirme
    for it in range(8):
        P = np.array([x.co for x in bm.verts]); A = np.array([np.mean([e.other_vert(x).co for e in x.link_edges], 0) for x in bm.verts])
        N = np.stack([(f(P+d)-f(P-d)) for d in np.eye(3)*.004], -1); N /= np.linalg.norm(N, axis=1, keepdims=True)+1e-9
        D = A-P; D -= N*(D*N).sum(1, keepdims=True); mid = np.abs(P[:, 0]) < 1e-3; D[mid, 0] = 0; P = P+D*np.broadcast_to(relax(P), len(P))[:, None]
        for _ in range(3):
            N = np.stack([(f(P+d)-f(P-d)) for d in np.eye(3)*.004], -1); N /= np.linalg.norm(N, axis=1, keepdims=True)+1e-9; N[mid, 0] = 0; P = P-N*np.clip(f(P), -.03, .03)[:, None]*.8
        for x, c in zip(bm.verts, P): x.co = c
        if it % 2: bmesh.ops.beautify_fill(bm, faces=bm.faces, edges=bm.edges, method="AREA")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.verts.index_update()
    vs = [tuple(x.co) for x in bm.verts]; fs = [[x.index for x in q.verts] for q in bm.faces]
    bm.free(); bpy.data.objects.remove(ob); return vs, fs
def grad(f, p, e=.004):
    p = np.array(p, float)
    g = np.array([f((p+d)[None])[0]-f((p-d)[None])[0] for d in np.eye(3)*e]); return g/(np.linalg.norm(g)+1e-9)
def project(f, p, off=0.):
    p = np.array(p, float)
    for _ in range(12): p = p-grad(f, p)*(f(p[None])[0]-off)*.9
    return V(p), V(grad(f, p))

# ---------------------------------------------------------------- iskelet
BONES = {}  # ad: (baş, kuyruk, ebeveyn)
def B(n, h, t, par): BONES[n] = (V(h), V(t), par)
B("Root", (0, 0, 0), (0, 0, .4), None)
B("Hips", (0, .75, 1.65), (0, .15, 1.65), "Root")
B("Spine", (0, .15, 1.65), (0, -.45, 1.65), "Hips")
B("Chest", (0, -.45, 1.65), (0, -1.0, 1.85), "Spine")
B("Neck", (0, -1.0, 1.9), (0, -1.3, 2.52), "Chest")
B("Head", (0, -1.3, 2.52), (0, -2.0, 2.6), "Neck")
HALO_C, HALO_N = V((0, -1.2, 3.52)), V((0, .56, .83)).normalized()
B("Halo", HALO_C, HALO_C+HALO_N*.3, "Head")
TAIL = [(0, 1.1, 1.78), (0, 1.36, 1.56), (0, 1.56, 1.25), (0, 1.76, .98), (0, 2.02, .8), (0, 2.32, .78), (0, 2.64, .92)]
for i in range(6): B(f"Tail{i+1}", TAIL[i], TAIL[i+1], f"Tail{i}" if i else "Hips")
B("TailCrystal", TAIL[6], (0, 3.0, 1.1), "Tail6")
W = [(.42, -.5, 2.0), (.62, -.14, 2.46), (.78, -.22, 3.03), (1.05, .44, 3.68)]
# kanat kristalleri: başlangıç, bitiş, yarı genişlik
FEATH = [((.86, .06, 3.17), (1.66, 1.72, 4.1), .2), ((.86, .04, 3.02), (1.62, 1.52, 3.3), .165), ((.82, 0, 2.89), (1.4, 1.17, 2.68), .15),
         ((.78, -.06, 2.76), (1.12, .66, 2.3), .125), ((.72, -.02, 2.55), (.88, .28, 2.12), .085), ((.65, .08, 2.36), (.7, .22, 2.06), .06)]
S = lambda p, s: (p[0]*s, p[1], p[2])
CORE_C = {}
for s, L in ((1, "L"), (-1, "R")):
    B("Ear"+L, S((.24, -1.36, 2.98), s), S((.4, -1.18, 3.32), s), "Head")
    for i in range(3): B(f"Wing{L}{i+1}", S(W[i], s), S(W[i+1], s), f"Wing{L}{i}" if i else "Chest")
    for i, (a, b, _) in enumerate(FEATH): B(f"Feather{L}{i+1}", S(a, s), S(b, s), f"Wing{L}{3 if i < 1 else 2}")
    B("FrontUpper"+L, S((.4, -.88, 1.45), s), S((.4, -.76, .8), s), "Chest")
    B("FrontLower"+L, S((.4, -.76, .8), s), S((.39, -.83, .2), s), "FrontUpper"+L)
    B("FrontPaw"+L, S((.39, -.83, .2), s), S((.39, -1.1, .06), s), "FrontLower"+L)
    B("BackUpper"+L, S((.38, .88, 1.6), s), S((.41, .72, .98), s), "Hips")
    B("BackLower"+L, S((.41, .72, .98), s), S((.4, 1.3, .68), s), "BackUpper"+L)
    B("BackAnkle"+L, S((.4, 1.3, .68), s), S((.39, 1.28, .2), s), "BackLower"+L)
    B("BackPaw"+L, S((.39, 1.28, .2), s), S((.39, 1.0, .06), s), "BackAnkle"+L)
cp, cn = project(body_sdf, (.6, -.2, 1.57)); cn = V((cn.x, cn.y*.3, cn.z*.5)).normalized()
SIDE = (cp, cn); chp, _ = project(body_sdf, (0, -1.6, 1.62)); chn = V((0, -1, .1)).normalized()
B("CoreL", cp, cp+cn*.25, "Spine"); B("CoreR", S(cp, -1), S(cp+cn*.25, -1), "Spine"); B("CoreChest", chp, chp+chn*.25, "Chest")
SKIN = ["Hips", "Spine", "Chest", "Neck", "Head"]+[a+L for L in "LR" for a in ("FrontUpper", "FrontLower", "BackUpper", "BackLower", "BackAnkle", "FrontPaw", "BackPaw")]
def seg(p, a, b): d = b-a; t = max(0, min(1, (p-a).dot(d)/d.dot(d))); return (p-a-d*t).length
RAD = {"Hips": .3, "Spine": .35, "Chest": .4, "Neck": .2, "Head": .2}
def skin(p):
    p = V(p); w = {}
    for n in SKIN:
        if n[-1] in "LR" and n[-2:] != "ne" and n not in RAD and (p.x > 0) != (n[-1] == "L"): continue
        d = max(seg(p, *BONES[n][:2])-RAD.get(n, .1), .02); w[n] = d**-3.2
    top = sorted(w.items(), key=lambda x: -x[1])[:4]; s = sum(x for _, x in top)
    top = [(n, x/s) for n, x in top if x/s > .04]; s = sum(x for _, x in top); return {n: x/s for n, x in top}

# ---------------------------------------------------------------- parça toplayıcı
G = {k: dict(v=[], f=[], c=[], w=[]) for k in ("Body", "Gold", "Crystal", "GlowCyan", "GlowGold")}
def add(grp, vs, fs, col, w):
    """col: renk | f(yüz_merkezi, normal, köşe)->renk ; w: kemik adı | dict | f(p)->dict"""
    g = G[grp]; o = len(g["v"]); vs = [V(x) for x in vs]
    for v in vs:
        g["v"].append(v); g["w"].append({w: 1.} if isinstance(w, str) else w(v) if callable(w) else w)
    for f in fs:
        c = sum((vs[i] for i in f), V())/len(f); n = V()
        for i in range(len(f)): n += vs[f[i]].cross(vs[f[(i+1) % len(f)]])
        n.normalize(); g["f"].append([o+i for i in f])
        g["c"].append([lin(col(c, n, vs[i]) if callable(col) else col) for i in f])
def tone(base, amt=.09):
    memo = {}
    def f(c, n, v):
        k = tuple(np.round(c, 4)); r = memo.setdefault(k, random.uniform(-1, 1)); return np.clip(base*(1+amt*r), 0, 1)
    return f
def frame(n, up=(0, 0, 1)):
    n = V(n).normalized(); u = V(up); u = u-n*u.dot(n)
    if u.length < 1e-4: u = V((0, 1, 0))-n*n.y
    u.normalize(); return u.cross(n), u, n   # sağ, yukarı, normal
def fix(vs, fs):
    bm = bmesh.new(); b = [bm.verts.new(v) for v in vs]
    for f in fs:
        try: bm.faces.new([b[i] for i in f])
        except ValueError: pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.verts.index_update()
    r = [tuple(x.co) for x in bm.verts], [[x.index for x in f.verts] for f in bm.faces]; bm.free(); return r
def tube(pts, rad, n, tip=True, up=(0, 0, 1), flat=1., rot=0., base=True):
    pts = [V(p) for p in pts]; vs, fs = [], []; pr = None
    for i, p in enumerate(pts):
        t = ((pts[min(i+1, len(pts)-1)]-p).normalized() if i < len(pts)-1 else V())+((p-pts[i-1]).normalized() if i else V()); t.normalize()
        if pr is None: r, u, _ = frame(t, up)
        else: u = (pr-t*pr.dot(t)).normalized(); r = u.cross(t)
        pr = u
        if tip and i == len(pts)-1: vs.append(p); break
        for k in range(n):
            a = rot+2*math.pi*k/n; vs.append(p+(r*math.cos(a)*flat+u*math.sin(a))*rad[i])
    m = len(pts)-(1 if tip else 0)
    for i in range(m-1):
        for k in range(n): fs.append([i*n+k, i*n+(k+1) % n, (i+1)*n+(k+1) % n, (i+1)*n+k])
    if tip:
        for k in range(n): fs.append([(m-1)*n+k, (m-1)*n+(k+1) % n, len(vs)-1])
    else: fs.append([(m-1)*n+k for k in range(n)])
    if base: fs.append(list(range(n))[::-1])
    return fix(vs, fs)
def torus(c, n, R, r, segs, sides, sq=1., rx=1., up=(0, 0, 1)):
    a, b, n = frame(n, up); c = V(c); vs, fs = [], []
    for i in range(segs):
        t = 2*math.pi*i/segs; d = a*math.cos(t)*rx+b*math.sin(t)
        for k in range(sides):
            q = 2*math.pi*(k+.5)/sides; vs.append(c+d*(R+r*math.cos(q))+n*r*sq*math.sin(q))
    for i in range(segs):
        for k in range(sides):
            j = (i+1) % segs; q = (k+1) % sides; fs.append([i*sides+k, j*sides+k, j*sides+q, i*sides+q])
    return fix(vs, fs)
def plate(c, n, outline, depth, inset=.75, up=(0, 0, 1), sink=.03, back=False):
    """Pahlı çokgen levha"""
    r, u, n = frame(n, up); c = V(c); m = len(outline); vs = []
    for z, s in ((-sink, 1), (depth*.55, 1), (depth, inset)): vs += [c+r*x*s+u*y*s+n*z for x, y in outline]
    fs = [[a*m+k, a*m+(k+1) % m, (a+1)*m+(k+1) % m, (a+1)*m+k] for a in (0, 1) for k in range(m)]+[[2*m+k for k in range(m)]]
    if back: fs.append(list(range(m)))
    v, f = fix(vs, fs)
    # açık arkada normaller dışa baksın
    fc = f[-1] if not back else f[-2]; a, b, d = (V(v[i]) for i in fc[:3])
    if (b-a).cross(d-b).dot(n) < 0: f = [x[::-1] for x in f]
    return v, f
def gem(c, n, outline, depth, up=(0, 0, 1)):
    r, u, n = frame(n, up); c = V(c); m = len(outline)
    vs = [c+r*x+u*y-n*.01 for x, y in outline]+[c+r*x*.5+u*y*.5+n*depth for x, y in outline]
    ccw = sum(outline[k][0]*outline[(k+1) % m][1]-outline[(k+1) % m][0]*outline[k][1] for k in range(m)) > 0
    fs = [[k, (k+1) % m, m+(k+1) % m, m+k] for k in range(m)]+[[m+k for k in range(m)]]
    a, b, d = V(vs[m]), V(vs[m+1]), V(vs[m+2])
    if (b-a).cross(d-b).dot(n) < 0: fs = [f[::-1] for f in fs]
    return vs, fs
def orb(c, r, n=8, rings=5):
    vs, fs = [V(c)+V((0, 0, r))], []
    for i in range(1, rings):
        t = math.pi*i/rings
        vs += [V(c)+V((math.sin(t)*math.cos(2*math.pi*(k+.5*i)/n), math.sin(t)*math.sin(2*math.pi*(k+.5*i)/n), math.cos(t)))*r for k in range(n)]
    vs.append(V(c)-V((0, 0, r))); e = len(vs)-1
    for k in range(n):
        q = (k+1) % n; fs += [[0, 1+k, 1+q], [e, 1+(rings-2)*n+q, 1+(rings-2)*n+k]]
        for i in range(rings-2):
            a, b = 1+i*n, 1+(i+1)*n
            fs += [[a+k, b+k, a+q], [a+q, b+k, b+q]]
    return fix(vs, fs)
def crystal(p0, p1, w, frac=.66, flat=.5, n=6, up=(0, 0, 1)):
    p0, p1 = V(p0), V(p1); d = p1-p0; r, u, _ = frame(d, up); vs = []
    for f, s in ((0, .07), (frac, 1.)):
        for k in range(n): a = 2*math.pi*k/n+math.pi/2; vs.append(p0+d*(f+(.035*math.cos(2*a) if s == 1 else 0))+(u*math.sin(a)+r*math.cos(a)*flat)*w*s)
    vs.append(p1); fs = [[k, (k+1) % n, n+(k+1) % n, n+k] for k in range(n)]+[[n+k, n+(k+1) % n, 2*n] for k in range(n)]+[list(range(n))[::-1]]
    return fix(vs, fs)
def crystal_col(p0, p1, warm=0.):
    p0, p1 = V(p0), V(p1); d = p1-p0; memo = {}
    def f(c, n, v):
        k = tuple(np.round(c, 4)); r = memo.setdefault(k, random.random()); t = (v-p0).dot(d)/d.dot(d)
        lit = sm(-.6, .45, n.z+(r-.5)*.4)
        a = mix(hx("8450dd"), hx("a98af5"), r); b = mix(hx("9fd0fb"), hx("e6f7ff"), r)
        x = mix(a, b, lit); x = mix(x, PINK, (.3+warm)*abs(math.sin(t*3+r*5))*(1-lit*.6)); return mix(x, ICE, .45*sm(.45, 1, t)*lit)
    return f
def strap(f, path, width, h, grp, col, w, endpoint=False, n=None, ridge=True):
    """SDF yüzeyine oturan kabartma kenarlı şerit"""
    P = [project(f, p) for p in path]; vs, prof = [], [(-1, -2.6), (-1, 1), (-.72, 1), (-.6, .55), (.6, .55), (.72, 1), (1, 1), (1, -2.6)] if ridge else [(-1, -.6), (-.6, 1), (.6, 1), (1, -.6)]
    m = len(prof); info = []
    for i, (p, nn) in enumerate(P):
        t = (P[min(i+1, len(P)-1)][0]-P[max(i-1, 0)][0]).normalized(); s = nn.cross(t).normalized(); info.append((p, nn, t, s))
        for a, b in prof: vs.append(p+s*a*width[i]+nn*b*h)
    fs = [[i*m+k, i*m+k+1, (i+1)*m+k+1, (i+1)*m+k] for i in range(len(P)-1) for k in range(m-1)]+[list(range(m)), [(len(P)-1)*m+k for k in range(m)]]
    add(grp, *fix(vs, fs), col, w); return info
def stroke(c, n, t, pts, r, h, grp, col, w, scale):
    """Rün çizgisi: yüzey üstünde ince prizma"""
    s = V(n).cross(t).normalized()
    for (x0, y0), (x1, y1) in pts:
        a, b = c+(t*x0+s*y0)*scale, c+(t*x1+s*y1)*scale; d = (b-a).normalized(); q = V(n).cross(d)*r
        vs = [a-q-n*.004, a+q-n*.004, b+q-n*.004, b-q-n*.004, a-q+n*h, a+q+n*h, b+q+n*h, b-q+n*h]
        add(grp, *fix(vs, [[4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [3, 2, 1, 0]]), col, w)
RUNES = [[((-.3, -.5), (-.3, .5)), ((-.3, .5), (.3, .1)), ((-.3, 0), (.3, -.4))], [((0, -.5), (0, .5)), ((0, .5), (.35, .2)), ((0, .5), (-.35, .2))],
         [((-.3, -.5), (-.3, .5)), ((.3, -.5), (.3, .5)), ((-.3, .2), (.3, -.2))], [((-.3, .5), (.3, .5)), ((.3, .5), (-.3, -.5)), ((-.3, -.5), (.3, -.5))],
         [((-.3, 0), (0, .5)), ((0, .5), (.3, 0)), ((.3, 0), (0, -.5)), ((0, -.5), (-.3, 0))], [((-.3, -.5), (-.3, .5)), ((-.3, .5), (.3, .5)), ((-.3, 0), (.2, 0))],
         [((0, -.5), (0, .5)), ((-.35, .5), (.35, .5)), ((-.25, -.1), (.25, -.1))], [((-.3, -.5), (0, .5)), ((0, .5), (.3, -.5))]]

# ---------------------------------------------------------------- GÖVDE + KAFA
memo = {}
def fur(c, n, v):
    k = tuple(np.round(c, 4)); r = memo.setdefault(k, (random.random(), random.random()))
    x = mix(LAV, LAV_L, .6*r[0]*sm(-.4, .8, n.z+.3)+.15); x = mix(x, LAV_D, .45*sm(.1, -.9, n.z))
    if r[1] > .8: x = mix(x, SKY, .5*sm(-.3, .6, n.z+.2))
    elif r[1] < .14: x = mix(x, PINK, .28)
    x = mix(x, LAV_D, .5*sm(1.0, .1, v.z))                                   # bacaklara doğru koyulaş
    head = c.y < -1.3 and c.z > 2.3
    front = c.y < -.95 and abs(c.x) < .24 and n.y < -.25 and c.z < 2.42 and not (c.z > 2.24 and c.y < -1.55)
    belly = n.z < -.35 and abs(c.x) < .36 and 1.0 < c.z < 1.5 and -1.3 < c.y < .55
    if front or belly: x = mix(hx("c9dcf3"), hx("a9bfe6"), r[0]); x = mix(x, hx("eef8ff"), .5*sm(1.6, 2.3, v.z))
    if head and c.z < 2.5 and c.y < -1.75: x = mix(x, hx("dccdf5"), .55)       # açık renk çene/burun
    return x
bv, bf = decimated(body_sdf, (-.9, -1.75, .1), (.9, 1.6, 3.0), .025, Q(960, 480), relax=lambda P: .45*np.clip((P[:, 2]-1.15)/.35, 0, 1)); add("Body", bv, bf, fur, skin)
hv, hf = decimated(head_sdf, (-.6, -2.25, 2.1), (.6, -.95, 3.25), .0165, Q(720, 380)); add("Body", hv, hf, fur, "Head")
pv, pf = decimated(paw_sdf, (-.27, -.35, -.05), (.27, .35, .5), .0125, Q(330, 130), relax=lambda P: .15)
for s, L in ((1, "L"), (-1, "R")):
    for nm, y in (("Front", -.93), ("Back", 1.18)):
        o = V((.39*s, y, 0)); add("Body", [o+V((x*s*1.08, yy*1.08, z)) for x, yy, z in pv], [f[::s] for f in pf], fur, nm+"Paw"+L)
        for x, yy in ((-.125, -.09), (-.045, -.15), (.045, -.15), (.125, -.09)):
            b = o+V((x*1.08, yy*1.08-.035, .06)); add("Body", *tube([b, b+V((0, -.05, -.005)), b+V((0, -.085, -.05))], [.022, .017, 0], 4), DEEP, nm+"Paw"+L)
# kuyruk: halkalı segmentler
trad = [.17, .135, .11, .092, .078, .064, .03]
for i in range(6):
    a, b = V(TAIL[i]), V(TAIL[i+1]); d = (b-a)
    if i == 0: a = a-d*.45
    add("Body", *tube([a-d*.04, a+d*.5, b+d*.07] if i < 5 else [a-d*.04, a+d*.55, b], [trad[i]*.96, trad[i]*.95, trad[i+1]*1.16] if i < 5 else [trad[5]*.96, .05, 0], 7, tip=i == 5, up=(0, 1, 1)), fur, f"Tail{i+1}")
def spike(base, n, back, h, w, bone, col, grp="Body"):
    base, n, back = V(base), V(n).normalized(), V(back).normalized(); s = n.cross(back).normalized()
    vs = [base-back*w*1.25-n*.05, base+s*w*.55-n*.05, base+back*w*.95-n*.05, base-s*w*.55-n*.05, base+n*h+back*w*1.3]
    add(grp, *fix(vs, [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [3, 2, 1, 0]]), col, bone)
def spk(c, n, v): return mix(hx("7f86e0"), hx("bcd2ff"), sm(1.5, 3.2, v.z)*.4+.45*abs(n.x)*random.random()+.2)
# sırt dikenleri
for i, (y, z, h) in enumerate([(-1.0, 3.0, .13), (-.92, 2.72, .16), (-.78, 2.44, .17), (-.58, 2.25, .15), (-.3, 2.2, .19), (-.02, 2.2, .16), (.27, 2.2, .16), (.57, 2.2, .17), (.88, 2.2, .18)]):
    f = head_sdf if i == 0 else body_sdf; p, n = project(f, (0, y, z)); n.x = 0; n.normalize(); w = {"Head": 1.} if i == 0 else skin(p)
    spike(p, n, V((0, n.z, -n.y)), h, .1, w, spk, "Crystal")
for i in range(5):
    a, b = V(TAIL[i]), V(TAIL[i+1]); d = (b-a).normalized(); n = V((0, -d.z, d.y)); p = a.lerp(b, .55 if i else .3)
    spike(p+n*trad[i]*.8, n, d, .16-.02*i, .085-.007*i, f"Tail{i+1}", spk, "Crystal")
for s, L in ((1, "L"), (-1, "R")):
    # dirsek / topuk tüyleri
    for (p, h, w, bn) in (((.4, -.6, 1.0), .15, .07, "FrontUpper"), ((.4, -.6, .87), .12, .06, "FrontUpper"), ((.4, 1.41, .74), .17, .06, "BackLower")):
        spike(S(p, s), (0, .75, .65), (0, .5, -.6), h, w, bn+L, fur)
    # yanak tüyleri
    for a, d, w in (((.31, -1.54, 2.71), (.21, .16, .03), .115), ((.32, -1.5, 2.58), (.24, .2, -.05), .13), ((.28, -1.48, 2.45), (.2, .2, -.1), .115), ((.23, -1.42, 2.36), (.12, .17, -.12), .08)):
        a, d = V(S(a, s)), V(S(d, s)); add("Body", *tube([a-d*.4, a+d*.25, a+d], [w, w*.75, 0], 5, flat=.55), fur, "Head")
    # kulaklar
    eb, et = V(S((.25, -1.4, 2.9), s)), V(S((.45, -1.2, 3.4), s)); add("Body", *tube([eb, eb.lerp(et, .4), et], [.13, .135, 0], 5, flat=.45, up=(s, -.5, 0), rot=.3), fur, "Ear"+L)
    e0 = eb.lerp(et, .12)+V((.0*s, -.078, .0)); en = V((.42*s, -.9, .16)); eu = et-eb
    add("Body", *plate(e0+(et-eb)*.27, en, [(-.075, -.13), (.075, -.13), (.085, .0), (.0, .25), (-.085, .0)], .016, .8, eu, .05), lambda c, n, v: mix(DEEP, hx("7d4fb0"), sm(3.0, 3.3, v.z)), "Ear"+L)
    # boynuzlar
    A = [(.17, -1.58, 2.98), (.25, -1.46, 3.24), (.37, -1.3, 3.46), (.42, -1.18, 3.72), (.36, -1.1, 3.94), (.31, -1.03, 4.2)]
    hc = lambda c, n, v: mix(mix(hx("9a88ee"), hx("d3bcff"), random.random()*.6+.2*n.z+.1), hx("a9dcff"), .55*sm(3.2, 4.2, v.z)*(.5+.5*random.random()))
    add("Crystal", *tube([S(p, s) for p in A], [.095, .078, .075, .062, .062, 0], 6, up=(1, 0, 0)), hc, "Head")
    add("Crystal", *tube([S(p, s) for p in [(.37, -1.3, 3.44), (.52, -1.2, 3.56), (.56, -1.13, 3.68), (.6, -1.06, 3.92)]], [.06, .052, .046, 0], 5, up=(0, 1, 0)), hc, "Head")
    add("Crystal", *tube([S(p, s) for p in [(.25, -1.46, 3.22), (.2, -1.5, 3.36), (.19, -1.49, 3.58)]], [.05, .045, 0], 5, up=(0, 1, 0)), hc, "Head")
    # gözler
    p, n = project(head_sdf, S((.215, -1.9, 2.735), s)); n = V((.52*s, -.85, .12)).normalized()
    al = [(-.115, -.045), (-.03, -.068), (.07, -.03), (.13, .052), (.03, .052), (-.06, .02)]; al = [(x*s, y) for x, y in al][::s]
    add("Body", *plate(p+n*.004, n, [(x*1.25, y*1.38) for x, y in al], .014, .9, sink=.07), hx("24123f"), "Head")
    add("GlowCyan", *gem(p+n*.018, n, [(x*.95, y*.95) for x, y in al], .022), CYAN, "Head")
# burun + ağız
add("Body", *plate((0, -2.135, 2.545), (0, -.93, .3), [(-.075, .035), (-.045, -.02), (0, -.055), (.045, -.02), (.075, .035), (0, .055)], .035, .7, sink=.06), hx("3b2560"), "Head")
def line(path, r): 
    pts = [project(head_sdf, p, .006)[0] for p in path]; add("Body", *tube(pts, [r]*(len(pts)-1)+[0], 4), hx("2c1850"), "Head")
line([(0, -2.2, 2.5), (0, -2.2, 2.45), (0, -2.2, 2.405)], .015)
for s in (1, -1): line([S(p, s) for p in [(0, -2.2, 2.405), (.07, -2.15, 2.385), (.14, -2.05, 2.395), (.2, -1.9, 2.42), (.25, -1.78, 2.47)]], .016)

# ---------------------------------------------------------------- ALTIN
gold = lambda c, n, v: mix(GOLD, GOLD_L, .5*sm(-.2, 1, n.z)) if n.z > -.3 else mix(GOLD, GOLD_D, .45)
edge = lambda c, n, v: GOLD_D
DIA = lambda a, b: [(0, b), (-a, 0), (0, -b), (a, 0)]
def ornament(c, n, a, b, w, up=(0, 0, 1)):
    add("Gold", *plate(c, n, DIA(a, b), .022, .72, up), gold, w); add("Gold", *plate(V(c)+V(n).normalized()*.021, n, DIA(a*.42, b*.42), .014, .5, up, .004), edge, w)
# yaka
for s, L in ((1, "L"), (-1, "R")):
    path = [(0, -.72, 2.42), (.13, -.73, 2.41), (.25, -.78, 2.36), (.38, -.92, 2.22), (.44, -1.06, 2.05), (.4, -1.22, 1.88), (.36, -1.36, 1.72), (.33, -1.42, 1.52), (.3, -1.42, 1.38)]
    I = strap(body_sdf, [S(p, s) for p in path], [.05, .052, .06, .085, .105, .125, .15, .1, .012], .045, "Gold", gold, "Chest")
    for i, rn in ((3, 0), (4, 4), (5, 2)):
        for q in (.0, .5):
            p = I[i][0].lerp(I[i+1][0], q); n = I[i][1].lerp(I[i+1][1], q).normalized(); t = I[i][2]
            stroke(p+n*.028, n, t, RUNES[(rn+int(q*6)) % 8], .007, .012, "Gold", edge, "Chest", .095)
    ornament(I[6][0]+I[6][1]*.028, I[6][1], .085, .12, "Chest", -I[6][2])
# bileklikler
for s, L in ((1, "L"), (-1, "R")):
    for bn, a, b, r in (("FrontLower", (.395, -.775, .66), (.39, -.822, .28), .165), ("BackAnkle", (.4, 1.298, .62), (.39, 1.285, .27), .15)):
        a, b = V(S(a, s)), V(S(b, s)); ax = (a-b).normalized(); rr, uu, _ = frame(ax, (0, -1, 0)); N = 8; vs = []; fs = []
        prof = [(1.02, .8), (1.02, 1.12), (.9, 1.2), (.84, 1.08), (.16, 1.08), (.1, 1.2), (-.02, 1.14), (-.02, .8)]
        for h, k in prof:
            for j in range(N):
                q = 2*math.pi*j/N+math.pi/2; pk = .055*max(0, abs(math.cos((q-math.pi/2)*1))**6) if h > .5 else 0
                vs.append(b+(a-b)*h+ax*pk+(rr*math.cos(q)+uu*math.sin(q))*r*k)
        m = len(prof)
        for i in range(m-1):
            for j in range(N): fs.append([i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j])
        fs += [list(range(N)), [(m-1)*N+j for j in range(N)]]
        add("Gold", *fix(vs, fs), gold, bn+L); mid = a.lerp(b, .5)
        for j in range(4):
            q = math.pi/2*j; d = rr*math.cos(q)+uu*math.sin(q); ornament(mid+d*r*1.075, d, .052, .1, bn+L, ax)
        for j in range(4 if not LITE else 0):
            q = math.pi/2*(j+.5); d = rr*math.cos(q)+uu*math.sin(q); stroke(mid+d*r*1.075, d, ax, RUNES[(j*3+1) % 8], .007, .01, "Gold", edge, bn+L, .1)
# taç
for s in (1, -1):
    strap(head_sdf, [S(p, s) for p in [(.0, -1.98, 2.84), (.1, -1.93, 2.87), (.22, -1.84, 2.92), (.32, -1.66, 2.98), (.36, -1.48, 3.02)]], [.075, .075, .07, .06, .012], .032, "Gold", gold, "Head")
fp, fn = project(head_sdf, (0, -1.9, 3.0)); fn = V((0, -.8, .6)).normalized(); fp = fp-fn*.005
add("Gold", *plate(fp, fn, [(0, .3), (-.15, .02), (-.05, -.16), (0, -.2), (.05, -.16), (.15, .02)], .055, .74, sink=.05), gold, "Head")
add("GlowCyan", *gem(fp+fn*.057, fn, DIA(.066, .135), .035), CYAN, "Head")
# kanat kolları
for s, L in ((1, "L"), (-1, "R")):
    w = [V(S(p, s)) for p in W]; out = V((s, -.25, .1)).normalized()
    add("Gold", *tube([w[0]-(w[1]-w[0])*.25, w[0]+(w[1]-w[0])*.2, w[0]+(w[1]-w[0])*.28, w[1]], [.17, .15, .115, .085], 6, tip=False, up=out, flat=.8), gold, f"Wing{L}1")
    add("Gold", *tube([w[1]-(w[2]-w[1])*.12, w[1]+(w[2]-w[1])*.08, w[1].lerp(w[2], .55), w[2]], [.075, .1, .075, .1], 6, tip=False, up=out, flat=.85), gold, f"Wing{L}2")
    d = w[3]-w[2]; k = w[2]+d*.45+V((0, .04, -.05)); add("Gold", *tube([w[2]-d*.05, w[2]+d*.15, k, k.lerp(w[3], .55)+V((0, .01, 0)), w[3]], [.1, .105, .08, .06, 0], 6, up=out, flat=.7), gold, f"Wing{L}3")
    for q, zz in ((1, .0), (-1, .0)):
        n = V((s*q, -.3*q, .0)).normalized(); c = w[2]+n*.045
        add("Gold", *plate(c, n, DIA(.15, .23), .05, .6, d.lerp(w[2]-w[1], .6), .055), gold, f"Wing{L}2"); add("GlowCyan", *gem(c+n*.05, n, DIA(.06, .1), .028, d.lerp(w[2]-w[1], .6)), CYAN, f"Wing{L}2")
    for i, (a, b, wd) in enumerate(FEATH):
        a, b = V(S(a, s)), V(S(b, s)); add("Crystal", *crystal(a, b, wd, flat=.42, up=(b-a).cross(V((s, -.42, .1)))), crystal_col(a, b), f"Feather{L}{i+1}")

# ---------------------------------------------------------------- ÖZÜT ÇEKİRDEKLERİ
rg = Q(24, 12); ng = lambda k, r, o=0, sx=1: [(math.cos(2*math.pi*(i+o)/k)*r*sx, math.sin(2*math.pi*(i+o)/k)*r) for i in range(k)]
def core(c, n, R, bone, base, sq=1.):
    c, n = V(c), V(n).normalized(); a, b, _ = frame(n)
    add("GlowCyan", *orb(c+n*.035, R*.36, Q(10, 7), Q(6, 4)), CYAN_L, bone)
    for i in range(3):
        an = math.pi*i/3+.35; ax = a*math.cos(an)+b*math.sin(an); ti = (n+n.cross(ax)*.22).normalized()
        add("Gold", *torus(c+n*.055, ti, R*.98, .0165, rg, Q(5, 4), 1., .5, ax), gold, bone)
def dome(grp, c, n, outl, h, col, w, mid=.62):
    r, u, n = frame(n); c = V(c); m = len(outl); vs = [c+r*x+u*y for x, y in outl]+[c+r*x*mid+u*y*mid+n*h*.7 for x, y in outl]+[c+n*h]
    fs = [[k, (k+1) % m, m+(k+1) % m, m+k] for k in range(m)]+[[m+k, m+(k+1) % m, 2*m] for k in range(m)]
    add(grp, vs, fs, col, w)
def corecol(c0, R): return lambda c, n, v: mix(mix(CYAN_L, CYAN, sm(0, .55, (v-c0).length/R)), hx("2a9fd8"), sm(.5, 1, (v-c0).length/R)*(.7+.3*random.random()))
for s, L in ((1, "L"), (-1, "R")):
    c, n = V(S(SIDE[0], s)), V(S(SIDE[1], s)); rb = "Spine"; r, u, _ = frame(n); m = 9; vs, fs = [], []
    for rad, z in ((.375, -.16), (.4, .03), (.37, .065), (.315, .065), (.29, .01), (.29, -.08)): vs += [c+(r*x+u*y)*rad+n*z for x, y in ng(m, 1, .25)]
    for i in range(5):
        for k in range(m): fs.append([i*m+k, i*m+(k+1) % m, (i+1)*m+(k+1) % m, (i+1)*m+k])
    add("Gold", vs, fs, gold, rb); dome("Crystal", c-n*.0, n, ng(m, .3, .25), .035, corecol(c, .3), rb); core(c+n*.045, n, .26, "Core"+L, None)
hexo = [(0, .4), (-.2, .3), (-.27, .08), (-.24, -.17), (-.12, -.36), (0, -.42), (.12, -.36), (.24, -.17), (.27, .08), (.2, .3)]
vs = [project(body_sdf, (x*1.15, -1.7, chp.z+y*1.05))[0] for x, y in hexo]; hub = chp+chn*.035; m = len(hexo)
inner = [project(body_sdf, (x*.6, -1.7, chp.z+y*.6))[0]+chn*.055 for x, y in hexo]
add("Crystal", [v-chn*.05 for v in vs]+[v+chn*.03 for v in vs]+inner+[hub+chn*.01], [[i*m+k, i*m+(k+1) % m, (i+1)*m+(k+1) % m, (i+1)*m+k] for i in (0, 1) for k in range(m)]+[[2*m+k, 2*m+(k+1) % m, 3*m] for k in range(m)], corecol(hub, .42), "Chest")
core(hub-chn*.02, chn, .29, "CoreChest", None)
# kuyruk kristalleri
t = V(TAIL[6])
for a, b, wd in (((0, .06, .03), (.06, .72, .5), .15), ((-.03, -.06, .1), (-.16, .16, .56), .1), ((.05, -.14, .12), (.16, -.2, .42), .06), ((.05, .08, -.05), (.18, .55, -.08), .09), ((-.05, -.08, -.1), (-.16, .24, -.32), .075), ((-.08, .06, .0), (-.4, .5, .14), .085), ((.09, .05, .04), (.42, .42, .2), .08)):
    a, b = t+V(a), t+V(b); add("Crystal", *crystal(a, b, wd, .6, .6, up=(1, .3, 0)), crystal_col(a, b, .35), "TailCrystal")
# rünlü hale
hs = Q(48, 24)
for z, r in ((.062, .72), (-.062, .72)): add("GlowGold", *torus(HALO_C+HALO_N*z, HALO_N, r, .014, hs, 4), hx("ffc93a"), "Halo")
ha, hb, _ = frame(HALO_N, (0, 1, 0)); vs, fs = [], []
for i in range(hs):
    d = ha*math.cos(2*math.pi*i/hs)+hb*math.sin(2*math.pi*i/hs); vs += [HALO_C+d*rr+HALO_N*z for rr, z in ((.723, .06), (.723, -.06), (.712, -.06), (.712, .06))]
for i in range(hs): j = (i+1) % hs; fs += [[i*4+k, i*4+(k+1) % 4, j*4+(k+1) % 4, j*4+k] for k in range(4)]
add("Gold", *fix(vs, fs), hx("c98a1c"), "Halo")
nr = Q(24, 12)
for i in range(nr):
    q = 2*math.pi*(i+.5)/nr; d = ha*math.cos(q)+hb*math.sin(q); tt = -ha*math.sin(q)+hb*math.cos(q)
    for sg, rr in ((1, .722), (-1, .71)) if not LITE else ((1, .722),): stroke(HALO_C+d*rr, d*sg, tt*sg, RUNES[i % Q(8, 4)], .008, .008, "GlowGold", hx("ffe9a0"), "Halo", .085)

# ---------------------------------------------------------------- Blender nesneleri
arm = bpy.data.armatures.new("SentinelRig"); rig = bpy.data.objects.new("SentinelRig", arm); bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
for n, (h, t, p) in BONES.items():
    e = arm.edit_bones.new(n); e.head, e.tail = h, t; e.use_deform = True
    if p: e.parent = arm.edit_bones[p]
bpy.ops.object.mode_set(mode="OBJECT")
OBJ = {}
for k, g in G.items():
    me = bpy.data.meshes.new(k); me.from_pydata(g["v"], [], g["f"]); print(k, "nokta", len(g["v"])); ob = bpy.data.objects.new(k, me); bpy.context.collection.objects.link(ob)
    at = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER"); i = 0
    for cs in g["c"]:
        for c in cs: at.data[i].color = (*c, 1); i += 1
    vg = {}
    for vi, w in enumerate(g["w"]):
        for n, x in w.items(): vg.setdefault(n, None); vg[n] = vg[n] or ob.vertex_groups.new(name=n); vg[n].add([vi], x, "REPLACE")
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces); bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges); bm.to_mesh(me); bm.free(); me.validate()
    for p in me.polygons: p.use_smooth = False
    ob.parent = rig; md = ob.modifiers.new("Armature", "ARMATURE"); md.object = rig; OBJ[k] = ob
print("TRIS", {k: len(o.data.polygons) for k, o in OBJ.items()}, "toplam", sum(len(o.data.polygons) for o in OBJ.values()), "kemik", len(BONES))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "stage1.blend"))

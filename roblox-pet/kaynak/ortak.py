"""build_medusa / finalize_medusa için ortak geometri yardımcıları."""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion
from skimage.measure import marching_cubes
mix = lambda a, b, t: a*(1-t)+b*t
def sm(a, b, x): t = float(np.clip((x-a)/(b-a), 0, 1)); return t*t*(3-2*t)
def hx(h): return np.array([int(h[i:i+2], 16)/255 for i in (0, 2, 4)])
def lin(c): c = np.clip(c, 0, 1); return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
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
def fix(vs, fs):
    bm = bmesh.new(); b = [bm.verts.new(v) for v in vs]
    for f in fs:
        try: bm.faces.new([b[i] for i in f])
        except ValueError: pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.verts.index_update()
    r = [tuple(x.co) for x in bm.verts], [[x.index for x in f.verts] for f in bm.faces]; bm.free(); return r
def frame(n, up=(0, 0, 1)):
    n = V(n).normalized(); u = V(up); u = u-n*u.dot(n)
    if u.length < 1e-4: u = V((0, 1, 0))-n*n.y
    u.normalize(); return u.cross(n), u, n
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

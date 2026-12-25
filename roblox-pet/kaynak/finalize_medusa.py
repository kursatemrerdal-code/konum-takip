"""stage1.blend -> UV + doku + 5 animasyon + GLB/FBX. Kullanım: python finalize_medusa.py <klasor> <ad> [doku_px] [nobake]"""
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector as V, Quaternion as QT, Matrix
D, NAME = os.path.abspath(sys.argv[1]), sys.argv[2]; PX = int(sys.argv[3]) if len(sys.argv) > 3 else 1024; BAKE = "nobake" not in sys.argv
bpy.ops.wm.open_mainfile(filepath=os.path.join(D, "stage1.blend")); sc = bpy.context.scene; rig = bpy.data.objects["MedusaRig"]; META = json.loads(rig["meta"]); SC = META["sc"]
sc.render.engine = "CYCLES"; sc.cycles.samples = 10; sc.render.bake.margin = 5; sc.cycles.use_denoising = False
SET = dict(Body=(0, .5, PX), Scales=(.1, .35, PX), Snakes=(0, .38, PX), Gold=(1, .3, PX), GlowPink=(0, .15, 128), GlowEyes=(0, .3, 128))
RIM = dict(Body=((.8, .7, 1, 1), .012, .22), Scales=((.75, .85, .8, 1), .008, .3), Snakes=((.45, .85, .3, 1), .01, .35), Gold=((1, .86, .45, 1), .006, .6))
if BAKE:
    os.makedirs(os.path.join(D, "textures"), exist_ok=True); MT = {}
    for k, (metal, rough, px) in SET.items():
        ob = bpy.data.objects[k]; bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob; ob.data.uv_layers.new(name="UVMap"); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.002 if px > 200 else .001); bpy.ops.object.mode_set(mode="OBJECT")
        img = bpy.data.images.new(f"{NAME}_{k}_Color", px, px); m = bpy.data.materials.new(k); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; N.clear()
        out = N.new("ShaderNodeOutputMaterial"); em = N.new("ShaderNodeEmission"); col = N.new("ShaderNodeVertexColor"); col.layer_name = "Col"; tx = N.new("ShaderNodeTexImage"); tx.image = img; N.active = tx; L.new(em.outputs[0], out.inputs[0]); L.new(col.outputs[0], em.inputs[0])
        if k in RIM:
            ao = N.new("ShaderNodeAmbientOcclusion"); ao.samples = 5; ao.inputs["Distance"].default_value = .28; mr = N.new("ShaderNodeMapRange"); mr.inputs[1].default_value = .1; mr.inputs[2].default_value = .8; mr.inputs[3].default_value = .42; L.new(ao.outputs["AO"], mr.inputs[0])
            mul = N.new("ShaderNodeVectorMath"); mul.operation = "SCALE"; L.new(col.outputs[0], mul.inputs[0]); L.new(mr.outputs[0], mul.inputs["Scale"]); bv = N.new("ShaderNodeBevel"); bv.samples = 5; bv.inputs[0].default_value = RIM[k][1]
            ge = N.new("ShaderNodeNewGeometry"); dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L.new(bv.outputs[0], dt.inputs[0]); L.new(ge.outputs["True Normal"], dt.inputs[1]); e = N.new("ShaderNodeMapRange")
            for i, x in ((1, .998), (2, .95), (3, 0), (4, RIM[k][2])): e.inputs[i].default_value = x
            L.new(dt.outputs["Value"], e.inputs[0]); mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(e.outputs[0], mx.inputs[0]); L.new(mul.outputs[0], mx.inputs[6]); mx.inputs[7].default_value = RIM[k][0]; L.new(mx.outputs[2], em.inputs[0])
        ob.data.materials.clear(); ob.data.materials.append(m); MT[k] = (m, img, metal, rough)
    for k in SET: ob = bpy.data.objects[k]; bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.object.bake(type="EMIT")
    for k, (m, img, metal, rough) in MT.items():
        img.filepath_raw = os.path.join(D, "textures", img.name+".png"); img.file_format = "PNG"; img.save(); N, L = m.node_tree.nodes, m.node_tree.links; N.clear(); out = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled"); L.new(b.outputs[0], out.inputs[0]); t = N.new("ShaderNodeTexImage"); t.image = img
        L.new(t.outputs[0], b.inputs["Base Color"]); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
        if k[:4] == "Glow": L.new(t.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 1.
        bpy.data.objects[k].data.color_attributes.remove(bpy.data.objects[k].data.color_attributes["Col"])

# ------------------------------------------------------------ poz araçları
PB = rig.pose.bones; REST = {b.name: b.bone.matrix_local.copy() for b in PB}; HD = {n: m.translation.copy() for n, m in REST.items()}; TL = {b.name: b.bone.tail_local.copy() for b in PB}; DIR = {n: (TL[n]-HD[n]).normalized() for n in HD}
sin, cos, pi = math.sin, math.cos, math.pi; X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1)); I = QT()
R = lambda x=0, y=0, z=0: QT(Z, math.radians(z)) @ QT(Y, math.radians(y)) @ QT(X, math.radians(x))
def both(p, n, x=0, y=0, z=0): p[n+"L"] = R(x, y, z); p[n+"R"] = R(x, -y, -z)
ss = lambda a, b, t: (lambda u: u*u*(3-2*u))(min(1, max(0, (t-a)/(b-a)))); bump = lambda t, c, w: math.exp(-((t-c)/w)**2)
wrapb = lambda t, c, w: max(bump(t+o, c, w) for o in (-1, 0, 1))
def fr(d, u): d = V(d).normalized(); u = V(u); u = (u-d*u.dot(d)).normalized(); return Matrix((u.cross(d), d, u)).transposed()
def turn(d0, u0, d1, u1): return (fr(d1, u1) @ fr(d0, u0).transposed()).to_quaternion()
def chain(p, bones, rots):
    prev = I
    for b, q in zip(bones, rots): p[b] = prev.inverted() @ q; prev = q
SN = META["snakes"]; NS = len(SN); TN = META["tail"]
def snake(p, i, w, amp=8., jaw=8., aim=None, k=0., f=1, twist=0.):
    """dalgalanma + isteğe bağlı hedef yöne kilitlenme; jaw = ağız açıklığı (derece)"""
    s = SN[i]; ph = i*2.399; rots = []
    for j, b in enumerate(s["bones"]):
        g = 1 if j < 3 else .6; q = R(x=amp*g*sin(w*f+ph-j*.95), y=amp*.8*g*sin(w*f+ph*1.7-j*.8), z=amp*1.15*g*sin(w*f+ph*.6-j*1.1)+twist*(j+1))
        if aim is not None and k > 0:
            d0 = DIR[b] if j < 3 else V(s["dir"]); d1 = aim(j, i); t = turn(d0, Z if j == 3 else V((0, .01, 1)) if abs(d0.z) < .9 else Y, d1, Z if abs(d1.z) < .9 else Y) if j == 3 else d0.rotation_difference(d1); q = q.slerp(R(x=1.5*sin(w*9+ph)) @ t, k)
        rots.append(q)
    chain(p, s["bones"], rots); p[s["jaw"]] = QT(V(s["right"]), -math.radians(max(1, jaw)-24))
def tailcurl(p, w, a=1.):   # sarılı kuyruk: nefes + uç titreşimi
    for i, b in enumerate(TN):
        e = max(0, i-12)/5; p[b] = R(z=a*(.5*sin(w-i*.5)+7*e*sin(w*2-i*.8)), x=a*5*e*sin(w-i*.7))
RAD = META["rad"]; TJ = META["tj"]; UD = np.linspace(0, TJ[-1], 240)
def slither_tail(p, t):
    """sarmal çözülür: gövdeden geriye yayılan yılankavi dalga"""
    pos = np.array([0, 0, 3.62]); P = [pos.copy()]; du = UD[1]
    for u in UD[1:]:
        g = 1/(1+math.exp(-(u-3.1)*2.2)); pit = (1-g)*math.radians(78 if u > .8 else 85); th = 1.22*min(1, max(0, u-2)/3.2)*sin(2*pi*(u/7.4-t)); d = np.array([sin(th)*cos(pit), cos(th)*cos(pit), -sin(pit)])
        pos = pos+d*du; tz = float(np.interp(u, TJ, RAD))+.03
        if u > 3.2 or pos[2] < tz: pos[2] += (tz-pos[2])*.16
        P.append(pos.copy())
    P = np.array(P); c = V((0, 0, 3.62)); rots = []
    for i, b in enumerate(TN):
        L = (TL[b]-HD[b]).length/SC; q = V([np.interp(TJ[i+1], UD, P[:, k]) for k in range(3)]); d = (q-c).normalized(); c = c+d*L; dn = max(0, -d.z)
        rots.append(turn(DIR[b], -V(META["belly"][i]), d, V((0, dn, 1-dn+.02))))
    chain(p, TN, rots)
def arms(p, up, lo, ha, k):
    for s, L in ((1, "L"), (-1, "R")):
        m = lambda d: V((d[0]*s, d[1], d[2])).normalized(); chain(p, ["UpperArm"+L, "LowerArm"+L, "Hand"+L], [I.slerp(DIR[b+L].rotation_difference(m(d)), k) for b, d in (("UpperArm", up), ("LowerArm", lo), ("Hand", ha))])
def skirt(p, w, a, back=0):
    for k in range(6): p[f"Skirt{k}"] = R(x=a*sin(w-k)+back, y=a*.7*sin(w+k*1.3))
def common(p, w): both(p, "Earring", x=5*sin(w*2)); p["HairBack"] = R(x=2.5*sin(w*2-.7), y=2*sin(w))

# ------------------------------------------------------------ ANİMASYONLAR
def idle(t):
    """Yılan Uyanışı: her yılan kendi ritminde süzülür, sırayla tıslar"""
    w = 2*pi*t; p = {}; b = sin(w*3); p["Spine"] = R(x=.8*b, z=2*sin(w)); p["Chest"] = R(x=-1.4*b, y=1.2*sin(w)); p["Neck"] = R(z=3*sin(w-.5), x=b); p["Head"] = R(z=6*sin(w-.9), y=2.5*sin(w*2-.4), x=-1.5*b); common(p, w)
    for i in range(NS): h = wrapb(t, (i*5 % NS)/NS, .035); snake(p, i, w, 9, 7+3*sin(w*4+i)+44*h, lambda j, i: V((DIR[SN[i]["bones"][2]].x*.5, -1, .1)).normalized() if j > 1 else DIR[SN[i]["bones"][j]], .55*h, f=2+i % 2)
    both(p, "Clavicle", y=-1.5*b); both(p, "UpperArm", y=-3*sin(w*2), x=2*sin(w)); both(p, "LowerArm", y=-4*sin(w*2-.6)); both(p, "Hand", y=-5*sin(w*2-1.2)); both(p, "Fingers", y=-16+14*sin(w*3)); skirt(p, w*2, 2.5); tailcurl(p, w*2); return p
def slither(t):
    """Zehirli Sürünüş: sarmal çözülür, gövde dalgayla ters yönde salınır"""
    w = 2*pi*t; p = {}; s = sin(w+.6); p["Hips"] = R(z=7*s, x=4); p["Spine"] = R(z=-5*sin(w+.2), x=5); p["Chest"] = R(z=-5*sin(w-.2), x=3); p["Neck"] = R(z=2*sin(w-.5), x=-6); p["Head"] = R(z=2*sin(w-.8), x=-5); common(p, w)
    for i in range(NS): snake(p, i, w, 9, 14+10*sin(w*2+i), lambda j, i: (DIR[SN[i]["bones"][min(j, 2)]]+V((0, .55 if j < 2 else -.7, .1))).normalized(), .45)
    both(p, "UpperArm", x=16+4*sin(w), y=6); both(p, "LowerArm", x=-8, y=-5*sin(w)); p["UpperArmR"] = R(x=16-4*sin(w), y=-6); both(p, "Fingers", y=-14); skirt(p, w, 4, 9); slither_tail(p, t); return p
def gaze(t):
    """Taşlaştıran Bakış: geri çekil -> bütün yılanlar öne kilitlenir -> ışın"""
    s = t*3.5; w = 2*pi*t; wu = ss(.15, 1.05, s)*(1-ss(1.12, 1.3, s)); on = ss(1.12, 1.3, s)*(1-ss(2.75, 3.4, s)); sh = on*sin(s*70); p = {}
    p["Hips"] = R(x=-5*wu+3*on); p["Spine"] = R(x=-9*wu+8*on); p["Chest"] = R(x=-7*wu+8*on+.3*sh); p["Neck"] = R(x=-4*wu+4*on); p["Head"] = R(x=12*wu-13*on+.7*sh, z=.6*sh); common(p, w)
    fw = lambda j, i: V(((1, .75, .22, .0)[j]*DIR[SN[i]["bones"][0]].x*.9, (-.25, -.7, -1, -1)[j], max(.12, DIR[SN[i]["bones"][0]].z)*(.8, .5, .12, -.12)[j]+(.12 if j < 2 else 0))).normalized()
    bk = lambda j, i: (DIR[SN[i]["bones"][min(j, 2)]]+V((0, .9, .35))).normalized()
    for i in range(NS): snake(p, i, w, 7*(1-on), 7+58*on+4*sh, fw if on > 0 else bk, on if on > 0 else .6*wu, f=3)
    if on > 0: arms(p, (.75, .15, -.35), (.75, -.65, -.05), (.4, -.9, .3), on)
    else: arms(p, (.7, -.35, -.55), (-.45, -.75, .75), (-.5, -.35, .85), wu)
    both(p, "Fingers", y=18*wu-26*on); skirt(p, w*2, 2, 6*wu-6*on); tailcurl(p, w, 1+1.2*on); return p
def strike(t):
    """Yılan Saldırısı: 14 yılan sırayla fırlar, zehir tükürür"""
    s = t*3; w = 2*pi*t; go = ss(0, .3, s)*(1-ss(2.45, 2.95, s)); p = {}; kick = 0; p_ = {}
    for i in range(NS):
        t0 = .4+(i*5 % NS)*.125; e = ss(t0-.05, t0+.07, s)*(1-ss(t0+.16, t0+.5, s)); c = ss(t0-.4, t0-.12, s)*(1-ss(t0-.05, t0+.03, s)); kick += e
        x0 = DIR[SN[i]["bones"][0]]; ex = lambda j, i, x0=x0: V((x0.x*(.6, .25, .05, 0)[j], (-.75, -1, -1, -1)[j], max(0, x0.z)*(.55, .15, 0, 0)[j]-(.0, .08, .22, .15)[j])).normalized()
        pull = lambda j, i: (DIR[SN[i]["bones"][min(j, 2)]]+V((0, 1.1 if j < 2 else -.6, .3))).normalized()
        snake(p, i, w, 8*(1-e), 10*(1-go)+16*go+52*e, ex if e > c else pull, e if e > c else .8*c, f=3)
    k = min(1.4, kick); p["Hips"] = R(x=3*go); p["Spine"] = R(x=6*go+1.5*k); p["Chest"] = R(x=6*go+2*k, z=5*go*sin(s*5)); p["Neck"] = R(x=2*go); p["Head"] = R(x=-9*go+2*k, z=-3*go*sin(s*5)); common(p, w)
    arms(p, (.8, -.3, -.25), (.35, -1, .15), (.1, -1, .25), go); both(p, "Fingers", y=-20*go+10*go*sin(s*12)); skirt(p, w*2, 3, -4*go); tailcurl(p, w, 1+.8*go); return p
def reveal(t):
    """Kristal Doğuş (roll sonucu): koza -> patlama -> zafer pozu"""
    s = t*4; w = 2*pi*t; co = ss(0, .5, s)*(1-ss(1.35, 1.52, s)); op = ss(1.35, 1.58, s)*(1-ss(3.1, 4, s)); tr = ss(.6, 1.35, s)*co*sin(s*60); sh = op*(1-ss(1.6, 2.6, s))*sin(s*65); p = {}
    p["Hips"] = R(x=8*co-3*op); p["Spine"] = R(x=20*co-7*op+.5*tr); p["Chest"] = R(x=20*co-9*op+.5*sh); p["Neck"] = R(x=16*co-7*op); p["Head"] = R(x=18*co-10*op+.6*sh); common(p, w)
    cc = lambda j, i: V((DIR[SN[i]["bones"][0]].x*(1, .5, -.6, -.7)[j], (-.1, -.8, -.75, -.4)[j], (.35, .1, -.9, -.9)[j])).normalized()
    ou = lambda j, i: (V((DIR[SN[i]["bones"][0]].x*1.15, DIR[SN[i]["bones"][0]].y*.4-.1, DIR[SN[i]["bones"][0]].z+.22))+V((0, -.9 if j == 3 else 0, 0))).normalized()
    for i in range(NS): snake(p, i, w, 7*(1-co)*(1-.6*op)+tr, 3+60*op*(1-.55*ss(2, 3, s))+3*sh, ou if op > 0 else cc, op if op > 0 else co, f=4)
    if op > 0: arms(p, (.85, -.15, .4), (.6, -.2, .85), (.25, -.35, .95), op)
    else: arms(p, (.45, -.75, -.6), (-.75, -.5, .45), (-.65, -.1, .75), co)
    both(p, "Fingers", y=22*co-24*op); skirt(p, w*2, 2+5*abs(sh), 0); tailcurl(p, w*2, 1+1.5*op); return p
sc.render.fps = 30; rig.animation_data_create(); ACT = {}
for b in PB: b.rotation_mode = "QUATERNION"
for nm, fn, n in (("Idle", idle, 180), ("Slither", slither, 40), ("PetrifyGaze", gaze, 106), ("SnakeStrike", strike, 90), ("Reveal", reveal, 120)):
    ac = bpy.data.actions.new(nm); ac.use_fake_user = True; rig.animation_data.action = ac; F = list(range(0, n+1, 2)); K = {b.name: [] for b in PB}; prev = {}
    for f in F:
        p = fn(f/n)
        for b in PB:
            q = REST[b.name].to_quaternion(); l = q.inverted() @ p.get(b.name, I) @ q
            if b.name in prev and prev[b.name].dot(l) < 0: l.negate()
            prev[b.name] = l; K[b.name].append(l)
    PB[0].keyframe_insert("rotation_quaternion", frame=0); sl = rig.animation_data.action_slot; cb = ac.layers[0].strips[0].channelbag(sl)
    for x in list(cb.fcurves): cb.fcurves.remove(x)
    for b, ks in K.items():
        for c in range(4):
            fc = cb.fcurves.new(f'pose.bones["{b}"].rotation_quaternion', index=c); fc.keyframe_points.add(len(F)); fc.keyframe_points.foreach_set("co", [y for f, k in zip(F, ks) for y in (f, k[c])]); fc.keyframe_points.foreach_set("interpolation", [1]*len(F)); fc.update()
    ACT[nm] = (ac, n, sl)
def rest():
    rig.animation_data.action = None
    for b in PB: b.matrix_basis = Matrix()
rig.animation_data.action, rig.animation_data.action_slot = ACT["Slither"][0], ACT["Slither"][2]
for f in (0, 10, 20, 30): sc.frame_set(f); print("SLITHER kemik-yer farkı", f, [round((PB[b].tail.z/SC-RAD[i+1]), 2) for i, b in enumerate(TN)], "arka uzunluk", round(max(PB[b].tail.y for b in TN), 1))
if not BAKE:
    for nm, (ac, n, sl) in ACT.items(): tr = rig.animation_data.nla_tracks.new(); tr.name = nm; st = tr.strips.new(nm, 0, ac); st.action_slot = sl; tr.mute = True
    rest(); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, "anim.blend")); sys.exit()
rest(); sc.frame_set(0); bpy.ops.object.select_all(action="SELECT")
fbx = lambda f, an: bpy.ops.export_scene.fbx(filepath=os.path.join(D, f), use_selection=True, object_types={"MESH", "ARMATURE"}, add_leaf_bones=False, bake_anim=an, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_step=2, path_mode="STRIP" if an else "COPY", embed_textures=not an, apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="FACE")
fbx(NAME+".fbx", False)
if "Lite" not in NAME:
    for nm, (ac, n, sl) in ACT.items(): rig.animation_data.action = ac; rig.animation_data.action_slot = sl; sc.frame_start, sc.frame_end = 0, n; fbx(f"{NAME}_Anim_{nm}.fbx", True)
rest()
for nm, (ac, n, sl) in ACT.items(): tr = rig.animation_data.nla_tracks.new(); tr.name = nm; st = tr.strips.new(nm, 0, ac); st.action_slot = sl; tr.mute = True
bpy.ops.export_scene.gltf(filepath=os.path.join(D, NAME+".glb"), use_selection=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_frame_step=2, export_optimize_animation_size=True)
bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, NAME+".blend"))

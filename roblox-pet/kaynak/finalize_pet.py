"""stage1.blend -> UV + doku pişirme + animasyon + GLB/FBX.
Kullanım: python finalize_pet.py <klasor> <ad> [doku_px]"""
import bpy, sys, os, math
import numpy as np
from mathutils import Vector as V, Quaternion, Matrix
D, NAME = os.path.abspath(sys.argv[1]), sys.argv[2]; PX = int(sys.argv[3]) if len(sys.argv) > 3 else 1024
bpy.ops.wm.open_mainfile(filepath=os.path.join(D, "stage1.blend")); sc = bpy.context.scene; rig = bpy.data.objects["SentinelRig"]
sc.render.engine = "CYCLES"; sc.cycles.samples = 12; sc.render.bake.margin = 6; sc.cycles.use_denoising = False
SET = dict(Body=(0, .38, PX), Gold=(1, .28, PX), Crystal=(.05, .12, PX), GlowCyan=(0, .3, 128), GlowGold=(0, .3, 128))
MATS = {}
for k, (metal, rough, px) in SET.items():
    ob = bpy.data.objects[k]; bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    ob.data.uv_layers.new(name="UVMap"); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.003 if px > 200 else .001); bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new(f"{NAME}_{k}_Color", px, px); m = bpy.data.materials.new(k); m.use_nodes = True; nt = m.node_tree; N, L = nt.nodes, nt.links
    N.clear(); out = N.new("ShaderNodeOutputMaterial"); em = N.new("ShaderNodeEmission"); col = N.new("ShaderNodeVertexColor"); col.layer_name = "Col"
    tx = N.new("ShaderNodeTexImage"); tx.image = img; N.active = tx; L.new(em.outputs[0], out.inputs[0])
    if k[:4] == "Glow": L.new(col.outputs[0], em.inputs[0])
    else:
        ao = N.new("ShaderNodeAmbientOcclusion"); ao.samples = 6; ao.inputs["Distance"].default_value = .35
        mr = N.new("ShaderNodeMapRange"); mr.inputs[1].default_value = .15; mr.inputs[2].default_value = .85; mr.inputs[3].default_value = .42 if k != "Crystal" else .7; L.new(ao.outputs["AO"], mr.inputs[0])
        mul = N.new("ShaderNodeVectorMath"); mul.operation = "SCALE"; L.new(col.outputs[0], mul.inputs[0]); L.new(mr.outputs[0], mul.inputs["Scale"])
        bv = N.new("ShaderNodeBevel"); bv.samples = 6; bv.inputs[0].default_value = {"Body": .014, "Gold": .007, "Crystal": .012}[k]
        ge = N.new("ShaderNodeNewGeometry"); dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L.new(bv.outputs[0], dt.inputs[0]); L.new(ge.outputs["True Normal"], dt.inputs[1])
        e = N.new("ShaderNodeMapRange"); e.inputs[1].default_value = .998; e.inputs[2].default_value = .96; e.inputs[3].default_value = 0; e.inputs[4].default_value = {"Body": .42, "Gold": .6, "Crystal": .7}[k]; L.new(dt.outputs["Value"], e.inputs[0])
        mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(e.outputs[0], mx.inputs[0]); L.new(mul.outputs[0], mx.inputs[6]); mx.inputs[7].default_value = {"Body": (.78, .66, 1, 1), "Gold": (1, .86, .45, 1), "Crystal": (.93, .98, 1, 1)}[k]
        L.new(mx.outputs[2], em.inputs[0])
    ob.data.materials.clear(); ob.data.materials.append(m); MATS[k] = (m, img, metal, rough)
for k in SET:
    ob = bpy.data.objects[k]; bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.object.bake(type="EMIT")
os.makedirs(os.path.join(D, "textures"), exist_ok=True)
for k, (m, img, metal, rough) in MATS.items():
    img.filepath_raw = os.path.join(D, "textures", img.name+".png"); img.file_format = "PNG"; img.save()
    nt = m.node_tree; N, L = nt.nodes, nt.links; N.clear(); out = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled"); L.new(b.outputs[0], out.inputs[0])
    t = N.new("ShaderNodeTexImage"); t.image = img; L.new(t.outputs[0], b.inputs["Base Color"]); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if k[:4] == "Glow": L.new(t.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 1.6
    ob = bpy.data.objects[k]; ob.data.color_attributes.remove(ob.data.color_attributes["Col"])

# ------------------------------------------------------------ animasyon
PB = rig.pose.bones; REST = {b.name: b.bone.matrix_local.copy() for b in PB}; HEAD = {n: m.translation.copy() for n, m in REST.items()}
TAILP = {b.name: b.bone.tail_local.copy() for b in PB}
AX = dict(x=V((1, 0, 0)), y=V((0, 1, 0)), z=V((0, 0, 1))); sin, pi = math.sin, math.pi
def R(x=0, y=0, z=0): return Quaternion(AX["z"], math.radians(z)) @ Quaternion(AX["y"], math.radians(y)) @ Quaternion(AX["x"], math.radians(x))
def both(p, n, x=0, y=0, z=0): p[n.replace("*", "L")] = R(x, y, z); p[n.replace("*", "R")] = R(x, -y, -z)
yz = lambda v: np.array([v.y, v.z]); ang = lambda d: math.atan2(d[1], d[0]); rot = lambda a, v: np.array([math.cos(a)*v[0]-math.sin(a)*v[1], math.sin(a)*v[0]+math.cos(a)*v[1]])
wrap = lambda a: (a+pi) % (2*pi)-pi
def ik2(A, B, C, T):
    l1, l2 = np.linalg.norm(B-A), np.linalg.norm(C-B); d = T-A; L = min(max(np.linalg.norm(d), abs(l1-l2)+1e-3), (l1+l2)*.9995)
    s = np.sign((B-A)[0]*(C-A)[1]-(B-A)[1]*(C-A)[0]); a = ang(d)-s*math.acos(max(-1, min(1, (l1*l1+L*L-l2*l2)/(2*l1*L))))
    K = A+l1*np.array([math.cos(a), math.sin(a)]); E = A+d/np.linalg.norm(d)*L
    return wrap(a-ang(B-A)), wrap(ang(E-K)-ang(C-B))
def legs(p, foot, hip_dz=0.):
    """foot[(Front|Back, L|R)] = (ileri, yukarı, pati açısı rad) ; gövde X dönüşlerini telafi eder"""
    M = Matrix.Translation((0, 0, hip_dz)); tot = {}
    for n in ("Hips", "Spine", "Chest"):
        M = M @ Matrix.Translation(HEAD[n]) @ p.get(n, Quaternion()).to_matrix().to_4x4() @ Matrix.Translation(-HEAD[n]); tot[n] = (M.copy(), M.to_euler("XYZ").x)
    for (fb, s), (fw, up, pa) in foot.items():
        W_ = HEAD[fb+"Paw"+s]; m, a0 = tot["Chest" if fb == "Front" else "Hips"]; T = yz(m.inverted() @ (W_+V((0, -fw, up))))
        A, B_ = yz(HEAD[fb+"Upper"+s]), yz(HEAD[fb+"Lower"+s]); X = lambda a: Quaternion(AX["x"], a)
        if fb == "Front": a, b = ik2(A, B_, yz(W_), T); p["FrontUpper"+s] = X(a); p["FrontLower"+s] = X(b-a); p["FrontPaw"+s] = X(pa-a0-b)
        else:
            H = yz(HEAD["BackAnkle"+s]); f = pa*.5-fw*.35; a, b = ik2(A, B_, H, T-rot(f, yz(W_)-H))
            p["BackUpper"+s] = X(a); p["BackLower"+s] = X(b-a); p["BackAnkle"+s] = X(f-b); p["BackPaw"+s] = X(pa-a0-f)
STILL = {(f, s): (0, 0, 0) for f in ("Front", "Back") for s in "LR"}
HN = (TAILP["Halo"]-HEAD["Halo"]).normalized()
def spins(p, halo, core):
    p["Halo"] = Quaternion(HN, math.radians(halo))
    for c in ("CoreL", "CoreR", "CoreChest"): p[c] = Quaternion((TAILP[c]-HEAD[c]).normalized(), math.radians(core))
def tailwave(p, w, ax, az, lag=.7, base=0):
    for i in range(6): p[f"Tail{i+1}"] = R(x=ax*sin(w*2-i*lag)+base, z=az*sin(w-i*lag)*(1+.18*i))
    p["TailCrystal"] = R(x=6*sin(w*2-4), z=8*sin(w-5))
def feathers(p, w, a=4, spread=0):
    for i in range(6): both(p, f"Feather*{i+1}", x=a*.5*sin(w-i*.6)-spread*(2.5-i), y=a*sin(w-i*.6))
def idle(t):
    w = 2*pi*t; p = {}; b = sin(w*2); p["Spine"] = R(x=.7*b); p["Chest"] = R(x=-1.2*b); p["Neck"] = R(x=1.6*b, z=4*sin(w)); p["Head"] = R(x=-1.8*sin(w*2-.6), y=2.5*sin(w-.8), z=5*sin(w-.4))
    both(p, "Wing*1", y=2.5*sin(w*2-.3)); both(p, "Wing*2", y=2.5*sin(w*2-.8)); both(p, "Wing*3", x=2*sin(w*2-1.3), y=3*sin(w*2-1.3)); feathers(p, w*2)
    fl = math.exp(-((t-.6)/.018)**2)+math.exp(-((t-.67)/.018)**2); p["EarL"] = R(x=14*fl, y=10*fl); p["EarR"] = R(x=10*math.exp(-((t-.28)/.02)**2))
    tailwave(p, w, 1.5, 7); spins(p, 360*t, 240*t); legs(p, STILL); return p, 0
def gait(t, stride, lift, duty):
    f = {}
    for (fb, s), ph in {("Back", "L"): 0, ("Front", "L"): .25, ("Back", "R"): .5, ("Front", "R"): .75}.items():
        q = (t+ph) % 1
        if q < duty: f[(fb, s)] = (stride*(1-2*q/duty), 0, 0)
        else: u = (q-duty)/(1-duty); e = u*u*(3-2*u); f[(fb, s)] = (stride*(2*e-1), lift*sin(pi*u), .75*sin(pi*u)*(1-u*.9))
    return f
def walk(t):
    w = 2*pi*t; p = {}; p["Spine"] = R(x=1.2*sin(w*2)); p["Chest"] = R(x=-1.5*sin(w*2+.4)); p["Neck"] = R(x=2.5*sin(w*2+.6), z=2*sin(w)); p["Head"] = R(x=-2*sin(w*2+.9), z=-2*sin(w))
    both(p, "Wing*1", y=4*sin(w*2)); both(p, "Wing*2", y=3*sin(w*2-.6)); both(p, "Wing*3", y=4*sin(w*2-1.2)); feathers(p, w*2, 5)
    both(p, "Ear*", x=4*sin(w*2-1)); tailwave(p, w, 2, 9); spins(p, 120*t, 120*t); dz = -.075+.012*sin(w*2); legs(p, gait(t, .27, .17, .62), dz); return p, dz
def fly(t):
    w = 2*pi*t; p = {}; f = sin(w); p["Hips"] = R(x=-6+2*f); p["Chest"] = R(x=-3*f); p["Neck"] = R(x=7+2*sin(w-.6)); p["Head"] = R(x=2-2*sin(w-.9))
    both(p, "Wing*1", y=20+24*f, z=-8); both(p, "Wing*2", y=16+20*sin(w-.7)); both(p, "Wing*3", y=8+18*sin(w-1.3)); feathers(p, w-1.6, 9, 1.5)
    both(p, "Ear*", x=-12+4*sin(w-1)); tailwave(p, w, 3, 5, base=3); spins(p, 120*t, 120*t)
    k = 3*sin(w-.5)
    both(p, "FrontUpper*", x=-34+k); both(p, "FrontLower*", x=62+k); both(p, "FrontPaw*", x=22); both(p, "BackUpper*", x=22-k); both(p, "BackLower*", x=14); both(p, "BackAnkle*", x=8); both(p, "BackPaw*", x=30); return p, 0
def reveal(t):
    """Roll sonucu gösterisi: çök -> kanatları patlat + başı kaldır -> dinlenme"""
    s = lambda a, b: (lambda u: u*u*(3-2*u))(min(1, max(0, (t-a)/(b-a)))); cr = s(0, .2)*(1-s(.24, .36)); op = s(.24, .38)*(1-s(.74, 1)); sh = op*sin(2*pi*14*t); p = {}
    p["Hips"] = R(x=2*cr-3*op); p["Chest"] = R(x=5*cr-5*op); p["Neck"] = R(x=16*cr-16*op+.5*sh); p["Head"] = R(x=12*cr-20*op+.8*sh)
    both(p, "Wing*1", y=-10*cr+34*op, z=12*cr-12*op); both(p, "Wing*2", y=-8*cr+20*op+.8*sh); both(p, "Wing*3", y=-14*cr+16*op+1.4*sh, x=8*cr); feathers(p, 2*pi*t*4, 6*op*(1-op*.4), -4*cr+4.5*op)
    both(p, "Ear*", x=-18*cr+8*op); w = 2*pi*t*2
    for i in range(6): p[f"Tail{i+1}"] = R(x=-3*cr+7*op, z=7*op*sin(w-i*.7))
    e = s(0, 1); spins(p, 720*e, 720*e); dz = -.2*cr-.03*op; legs(p, STILL, dz); return p, dz
rig.animation_data_create()
for b in PB: b.rotation_mode = "QUATERNION"
sc.render.fps = 30; ACT = {}
for nm, fn, n in (("Idle", idle, 120), ("Walk", walk, 30), ("Fly", fly, 30), ("Reveal", reveal, 90)):
    ac = bpy.data.actions.new(nm); ac.use_fake_user = True; rig.animation_data.action = ac; prev = {}
    for fr in range(0, n+1, 2):
        p, dz = fn(fr/n)
        for b in PB:
            q = REST[b.name].to_quaternion(); l = q.inverted() @ p.get(b.name, Quaternion()) @ q
            if b.name in prev and prev[b.name].dot(l) < 0: l.negate()
            prev[b.name] = l; b.rotation_quaternion = l; b.keyframe_insert("rotation_quaternion", frame=fr, group=b.name)
        PB["Hips"].location = REST["Hips"].to_3x3().inverted() @ V((0, 0, dz)); PB["Hips"].keyframe_insert("location", frame=fr, group="Hips")
    ACT[nm] = (ac, n, rig.animation_data.action_slot)
for l in (l for a, _, _ in ACT.values() for la in a.layers for st in la.strips for cb in st.channelbags for fc in cb.fcurves for l in fc.keyframe_points): l.interpolation = "LINEAR"
def rest():
    rig.animation_data.action = None
    for b in PB: b.matrix_basis = Matrix()
# ------------------------------------------------------------ denetim: yürüyüşte pati yüksekliği
for nm in ("Idle", "Walk"):
    ac, n, sl = ACT[nm]; rig.animation_data.action = ac; rig.animation_data.action_slot = sl; lo = []
    for fr in range(0, n+1, max(2, n//10)): sc.frame_set(fr); lo.append(round(min(PB[f+"Paw"+s].head.z for f in ("Front", "Back") for s in "LR"), 3))
    print("pati min z", nm, lo)
rest(); bpy.ops.object.select_all(action="SELECT")
fbx = lambda f, an, types: bpy.ops.export_scene.fbx(filepath=os.path.join(D, f), use_selection=True, object_types=types, add_leaf_bones=False, bake_anim=an, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_step=2, path_mode="STRIP" if an else "COPY", embed_textures=not an, apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="FACE")
sc.frame_set(0); fbx(NAME+".fbx", False, {"MESH", "ARMATURE"})
for nm, (ac, n, sl) in ACT.items():
    if "Lite" in NAME: break
    rig.animation_data.action = ac; rig.animation_data.action_slot = sl; sc.frame_start, sc.frame_end = 0, n; fbx(f"{NAME}_Anim_{nm}.fbx", True, {"MESH", "ARMATURE"})
rest()
for nm, (ac, n, sl) in ACT.items():
    tr = rig.animation_data.nla_tracks.new(); tr.name = nm; st = tr.strips.new(nm, 0, ac); st.action_slot = sl; tr.mute = True
bpy.ops.export_scene.gltf(filepath=os.path.join(D, NAME+".glb"), use_selection=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_frame_step=2, export_yup=True, export_optimize_animation_size=True)
bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, NAME+".blend"))

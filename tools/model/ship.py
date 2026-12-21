"""The starship: a Blender script that renders it and traces its visible edges.

    blender -b --factory-startup -P tools/model/ship.py -- OUT_FOLDER e 96 1600 800

Camera "e" is the one in the header. The render was placed over a painted space scene
to make tools/images/hero-*.webp, and the traced edges became ship-lines.json. The
model itself is assets/ship.stl.
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
argv=sys.argv[sys.argv.index('--')+1:]  # out folder, camera letter, samples, width, height
OUT,CAM=argv[:2]; SAMPLES,W,H=map(int,argv[2:5])
random.seed(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene; objs=[]
def mat(name,col,metal=.6,rough=.35,emit=None,strength=0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    p.inputs['Base Color'].default_value=(*col,1); p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough
    if emit: p.inputs['Emission Color'].default_value=(*emit,1); p.inputs['Emission Strength'].default_value=strength
    return m
HULL=mat('hull',(.33,.38,.47),.8,.36); DARK=mat('dark',(.035,.05,.09),.7,.4); BLUE=mat('blue',(.02,.10,.62),.35,.3)
GLASS=mat('glass',(.01,.03,.07),.2,.05,(.05,.25,1),.05); GLOW=mat('glow',(0,0,0),0,.5,(.22,.62,1),26); LAMP=mat('lamp',(0,0,0),0,.5,(.5,.85,1),9)
def add(name,verts,faces,m,bevel=.03,panels=0):
    me=bpy.data.meshes.new(name); me.from_pydata(verts,[],faces); 
    bm=bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm,faces=bm.faces)
    if panels:
        for _ in range(panels):
            big=[f for f in bm.faces if f.calc_area()>.42 and len(f.verts)==4]
            if not big: break
            es=set()
            for f in random.sample(big,max(1,len(big)//2)):
                e=max(f.edges,key=lambda e:e.calc_length()); es.add(e)
            bmesh.ops.subdivide_edges(bm,edges=list(es),cuts=1,use_grid_fill=True)
        fs=[f for f in bm.faces if f.calc_area()>.06]
        r=bmesh.ops.inset_individual(bm,faces=fs,thickness=.025,depth=-.018,use_even_offset=True)
        for f in fs:
            if random.random()<.2: f.material_index=1
            elif random.random()<.05: f.material_index=2
    bm.to_mesh(me); bm.free()
    o=bpy.data.objects.new(name,me); sc.collection.objects.link(o)
    for x in ([m,DARK,BLUE] if m is HULL else [m]): me.materials.append(x)
    if bevel:
        b=o.modifiers.new('b','BEVEL'); b.width=bevel; b.segments=2; b.limit_method='ANGLE'; b.angle_limit=math.radians(28)
    objs.append(o); return o
def loft(name,secs,m,cy=0,cz=0,**k):
    # secs: x, halfwidth, top, bottom, chamfer 0..1
    v=[];f=[]
    for x,w,t,b,c in secs:
        ring=[(w*c,t),(w,t*.35),(w,-b*.35),(w*c,-b),(-w*c,-b),(-w,-b*.35),(-w,t*.35),(-w*c,t)]
        v+=[(x,cy+y,cz+z) for y,z in ring]
    n=8
    for i in range(len(secs)-1):
        for j in range(n): f.append((i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j))
    f.append(tuple(range(n))[::-1]); f.append(tuple((len(secs)-1)*n+j for j in range(n)))
    return add(name,v,f,m,**k)
def slab(name,pts,z0,z1,m,**k):   # polygon in xy, thickness tapering
    n=len(pts); v=[(x,y,zb+z1) for x,y,zb,_ in pts]+[(x,y,zb-z0*t) for x,y,zb,t in pts]
    f=[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)]
    return add(name,v,f,m,**k)
def box(c,s,m,bevel=.015):
    x,y,z=c;a,b,d=[q/2 for q in s]
    v=[(x+i*a,y+j*b,z+k*d) for i in(-1,1) for j in(-1,1) for k in(-1,1)]
    return add('box',v,[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],m,bevel=bevel)
def tube(x0,x1,y,z,r0,r1,m,n=24,bevel=.02,cap=True):
    v=[];f=[]
    for x,r in((x0,r0),(x1,r1)): v+=[(x,y+r*math.cos(2*math.pi*i/n),z+r*math.sin(2*math.pi*i/n)) for i in range(n)]
    f=[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)]
    if cap: f+=[tuple(range(n))[::-1],tuple(range(n,2*n))]
    return add('tube',v,f,m,bevel=bevel)
# main hull, nose at +x
loft('hull',[(-6.2,1.15,.75,.6,.6),(-5,1.55,1.0,.75,.62),(-2.2,1.6,1.08,.8,.6),(.6,1.32,.92,.7,.58),(3.4,.92,.62,.52,.55),(6.2,.5,.34,.3,.5),(8.6,.14,.1,.1,.5)],HULL,panels=9)
loft('spine',[(-5.6,.42,.55,.3,.6),(-3.6,.6,.72,.3,.6),(-.4,.5,.5,.3,.6),(1.4,.25,.12,.2,.6)],DARK,cz=.98)
loft('canopy',[(.9,.3,.12,.2,.6),(1.8,.52,.44,.2,.55),(3.1,.46,.4,.2,.5),(4.9,.14,.04,.2,.5)],GLASS,cz=.66,bevel=.04)
for s in(-1,1):
    slab('wing',[(1.4,1.1*s,0,1),(-1.6,3.5*s,-.16,.7),(-3.0,6.1*s,-.34,.35),(-4.9,6.3*s,-.34,.35),(-5.2,3.6*s,-.16,.7),(-5.6,1.2*s,0,1)][::s],.24,.12,HULL,panels=6)
    slab('stripe',[(.2,2.0*s,.02,.2),(-2.7,5.85*s,-.2,.2),(-3.1,5.85*s,-.2,.2),(-.4,2.0*s,.02,.2)][::s],.02,.14,BLUE,bevel=0)
    # winglet
    v=[(-2.9,6.12*s,-.4),(-5.0,6.3*s,-.4),(-6.1,6.75*s,1.5),(-5.1,6.7*s,1.5)]; t=.09*s
    add('winglet',v+[(x,y+t,z) for x,y,z in v],[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)],HULL)
    loft('nacelle',[(-6.6,.62,.62,.62,.55),(-5.6,.82,.82,.8,.55),(-3.2,.84,.84,.8,.55),(-.9,.66,.66,.6,.55),(-.2,.5,.46,.42,.55)],HULL,cy=2.75*s,cz=-.05,panels=7)
    loft('intake',[(-.24,.4,.36,.32,.55),(-.1,.4,.36,.32,.55)],DARK,cy=2.75*s,cz=-.05,bevel=0)
    tube(-7.0,-6.5,2.75*s,-.05,.66,.6,DARK); tube(-7.03,-6.98,2.75*s,-.05,.52,.52,GLOW,bevel=0)
    tube(.2,5.4,.95*s,-.42,.07,.05,DARK,12); box((.1,.95*s,-.42),(1.5,.3,.3),DARK)
    box((-3.0,6.2*s,-.38),(.16,.12,.12),LAMP,0)
    for i in range(6): box((-4.6+i*.62,1.62*s,.1),(.34,.1,.16),LAMP if i%2 else DARK,0)
    for i in range(16): box((random.uniform(-5,-.6),2.75*s+random.uniform(-.38,.38),.78),(random.uniform(.12,.6),random.uniform(.08,.3),random.uniform(.06,.16)),random.choice([HULL,DARK,DARK]))
tube(-6.6,-6.1,0,.05,.6,.66,DARK); tube(-6.63,-6.58,0,.05,.48,.48,GLOW,bevel=0)
for i in range(46):
    x=random.uniform(-5.2,.4); y=random.choice([-1,1])*random.uniform(.62,.86); box((x,y,1.02 if x<-1.8 else .95),(random.uniform(.12,.7),random.uniform(.07,.22),random.uniform(.05,.16)),random.choice([HULL,DARK,DARK]))
slab('fin',[(-3.2,-.07,0,1),(-5.4,-.07,0,1),(-5.4,.07,0,1),(-3.2,.07,0,1)],.1,.1,DARK) 
v=[(-3.4,-.06,1.6),(-5.5,-.06,1.5),(-6.5,-.04,3.0),(-5.7,-.04,3.0)]; add('tail',v+[(x,-y,z) for x,y,z in v],[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)],HULL)
# camera
cams={'a':((15.5,-15.5,5.2),(-.2,0,.2),58),'b':((-13,-17,6.5),(.4,0,.1),58),'c':((13,-13.5,-3.4),(0,0,.1),52),'e':((-16.5,-21,9.5),(.9,0,-.1),50),'f':((-14,-23,6.2),(.9,0,.1),50),'g':((-20,-17,8),(.6,0,0),50),'d':((3,-22,7.5),(.6,0,.2),60)}
loc,tgt,lens=cams[CAM]; cd=bpy.data.cameras.new('c'); cam=bpy.data.objects.new('c',cd); sc.collection.objects.link(cam); sc.camera=cam
cam.location=loc; cd.lens=lens; q=(Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_matrix().to_4x4(); cam.matrix_world=Matrix.Translation(loc)@q@Matrix.Rotation(math.radians({'a':-7,'b':6,'c':-9,'d':5,'e':8,'f':8,'g':9}[CAM]),4,'Z')
def area(loc,size,energy,col):
    l=bpy.data.lights.new('a','AREA'); l.size=size; l.energy=energy; l.color=col; o=bpy.data.objects.new('a',l); o.location=loc; o.rotation_euler=(-Vector(loc)).to_track_quat('-Z','Y').to_euler(); sc.collection.objects.link(o)
area((4,-14,12),6,5200,(.82,.9,1)); area((-14,9,8),6,9000,(.2,.5,1)); area((12,10,-3),8,2200,(.15,.35,1)); area((0,-8,-12),10,500,(.2,.4,1))
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; bg=next(n for n in w.node_tree.nodes if n.type=='BACKGROUND'); bg.inputs[0].default_value=(.02,.05,.14,1); bg.inputs[1].default_value=1.2
for o in objs:
    for p in o.data.polygons: p.use_smooth=False
sc.render.engine='CYCLES'; sc.cycles.samples=SAMPLES; sc.cycles.use_denoising=True
pr=bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type='OPTIX'; pr.get_devices()
for d in pr.devices: d.use=d.type=='OPTIX'
sc.cycles.device='GPU'; sc.render.film_transparent=True; sc.render.resolution_x=W; sc.render.resolution_y=H; sc.view_settings.look='AgX - Punchy'
sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_mode='RGBA'; sc.render.filepath=os.path.join(OUT,f'ship-{CAM}.png'); bpy.ops.render.render(write_still=True)
# visible feature edges -> polylines in 0..1 screen space (y down)
bpy.context.view_layer.update(); dg=bpy.context.evaluated_depsgraph_get(); cl=cam.matrix_world.translation; segs=[]; nose=None
def vis(p):
    d=p-cl; L=d.length; hit,hp,*_=sc.ray_cast(dg,cl,d.normalized(),distance=L); return (not hit) or (hp-cl).length>L-.05
def scr(p): c=world_to_camera_view(sc,cam,p); return (round(c.x,4),round(1-c.y,4))
for o in objs:
    for md in o.modifiers: md.show_viewport=False
dg=bpy.context.evaluated_depsgraph_get(); dg.update()
for o in objs:
    bm=bmesh.new(); bm.from_mesh(o.data)
    for e in bm.edges:
        lf=e.link_faces
        if len(lf)==2:
            v=cl-e.verts[0].co; s=(lf[0].normal.dot(v)>0)!=(lf[1].normal.dot(v)>0); a=e.calc_face_angle(0)
            if not s and a<math.radians(20): continue
        else: s=True
        a,b=e.verts[0].co.copy(),e.verts[1].co.copy(); n=max(3,min(24,int((b-a).length/.18)+2)); pts=[a.lerp(b,i/n) for i in range(n+1)]
        vs=[vis(p) for p in pts]; i=0
        while i<=n:
            if vs[i]:
                j=i
                while j<n and vs[j+1]: j+=1
                if j>i: segs.append((1 if s else 0,*scr(pts[i]),*scr(pts[j])))
                i=j+1
            else: i+=1
    bm.free()
json.dump({'segs':segs,'eng':[scr(Vector((-7.05,y,z))) for y,z in((2.75,-.05),(-2.75,-.05),(0,.05))]},open(os.path.join(OUT,f'ship-{CAM}.json'),'w')); print('SEGS',len(segs))

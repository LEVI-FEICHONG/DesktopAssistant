# -*- coding: utf-8 -*-
"""DeskP4 / first fit, mm. CadQuery 2.7.0. Body axes: x right, y up, z into the case.
All components including the wedge are exported in desk coordinates, Z up.
Run from the kit root: python Source/model.py ; python Source/plates.py
"""
import cadquery as cq
from pathlib import Path
from math import sin,cos,tan,radians
import json,sys
out=Path('.')
for d in ('CAD','3MF','STL','mesh'): (out/d).mkdir(exist_ok=True)
# ---- configurable interfaces ----
W,H,R,T=146.,140.,18.,2.6
SPLIT,DEPTH=14.,65.
ANGLE=12.; HEIGHT=28.
EPD_X,EPD_Y=0.,66.
AA_DX,AA_DY=0.,4.0             # measure from centre of PCB on delivery
WIN_W,WIN_H=87.8,66.6
KEY_Y,PITCH=14.5,20.32
KEY_OD,KEY_GAP,KEY_SEAT=10.,.30,10.30
SW_SLOT_PITCH,SW_SLOT_W=6.50,1.8
CAM_Y,APERTURE=121.5,16.
P4_X,P4_Y=-34.5,71.
P4_W,P4_H,P4_DX,P4_DY=85.,56.,58.,49.
DIFF_WALL=1.2
PILOT25=2.05
PILOT3=2.50
# -------------------------------
wp=cq.Workplane
A=radians(ANGLE); KEY_X=[(i-1.5)*PITCH for i in range(4)]
def box(x,y,z,w,h,d,r=0):
 b=wp('XY').box(w,h,d,centered=(True,True,False))
 if r:b=b.edges('|Z').fillet(r)
 return b.translate((x,y,z))
def pin(x,y,z,d,h):
 return wp('XY',origin=(x,y,z)).circle(d/2).extrude(h)
def bore(x,y,z,d,length,axis=(0,1,0)):
 return wp(obj=cq.Solid.makeCylinder(d/2,length,cq.Vector(x,y,z),cq.Vector(*axis)))
def face(x,y,z,w,h,d,r,edge=0):
 q=box(x,y,z,w,h,d,r)
 return q.edges('<Z').fillet(edge) if edge else q
def slot(x,y,z,w,h,d,r=1.5): # along x
 return box(x,y,z,w,h,d).edges('|X').fillet(r)
def across(x,y,z,w,h,d,r=1):
 return box(x,y,z,w,h,d).edges('|Y').fillet(r)
def world(shape):
 return shape.mirror('XY').rotate((0,0,0),(1,0,0),90-ANGLE).translate((0,0,HEIGHT))
def flip(shape):
 return shape.rotate((0,0,0),(1,0,0),180)
parts={}; refs={}
def add(name,obj,kind='body',ground=False,turn=False,only=False):
 print('add',name,flush=True)
 parts[name]=(obj if ground else world(obj),kind,flip(obj) if turn else obj,only)
def ref(name,obj,kind,ground=False):
 refs[name]=(obj if ground else world(obj),kind)
def merge(s,l):
 for p in l:s=s.union(p)
 return s
def remove(s,l):
 for p in l:s=s.cut(p)
 return s
def frame(z,d,front):
 outer=box(0,H/2,z,W,H,d,R)
 if front: outer=outer.edges('<Z').fillet(4.2)
 else: outer=outer.edges('>Z').fillet(6.0)
 cavity=box(0,H/2,z+T if front else z-2,W-T*2,H-T*2,d-T+2,R-T)
 cavity=cavity.edges('<Z' if front else '>Z').fillet(1.6 if front else 3.4)
 return outer.cut(cavity)
corners=[(x,y) for x in (-60.,60.) for y in (14.,H-14.)]
ey=EPD_Y+AA_DY;ex=EPD_X+AA_DX
def openings(z,d):
 return [box(ex,ey,z,WIN_W,WIN_H,d,2.1),pin(0,CAM_Y,z,APERTURE,d),box(-24.25,CAM_Y,z,25.6,8.8,d,2.3),pin(21,CAM_Y,z,3.4,d)]+[pin(x,KEY_Y,z,KEY_OD+KEY_GAP*2,d) for x in KEY_X]
front=frame(0,SPLIT,True)
front=remove(front,openings(-1,T+2))
# Slight lead-in around window and keys. Front side of printed shell goes on build plate.
front=front.faces('<Z').edges().chamfer(.38)
def bevel_camera(work):
 cone=wp(obj=cq.Solid.makeCone(APERTURE/2+2.18,APERTURE/2,2.18,cq.Vector(0,CAM_Y,-.08),cq.Vector(0,0,1)))
 return work.cut(cone)
front=bevel_camera(front)
keyposts=[-46.5,0.,46.5]
holders=[(x,y) for x in [-57.6,57.6] for y in [EPD_Y-24,EPD_Y+24]]
front=merge(front,[pin(x,y,2,10,SPLIT-2) for x,y in corners]+[pin(x,KEY_Y,2,7.6 if x else 5.6,KEY_SEAT-2) for x in keyposts]+[pin(x,y,2,7.2,6.2) for x,y in holders])
front=remove(front,[pin(x,y,4.6,PILOT3,11) for x,y in corners]+[pin(x,KEY_Y,3.9,PILOT25,8) for x in keyposts]+[pin(x,y,3.2,PILOT25,6) for x,y in holders])
# Four 16 mm long bearing pads on PCB margins; no glass clamping.
for x,y in holders: front=front.union(box((1 if x>0 else -1)*48.85,y,2.,4.3,16,3.8,.8))
# Concealed track, travel 20, running clearance 0.25 each end.
def guide():
 s=box(-13.45,CAM_Y,2.1,54.5,26.0,2.7,1.5)
 return s.cut(box(-13.45,CAM_Y,1,48.4,21.2,5))
front=front.union(guide())
# Reliefs above the microphone cable path; actual acoustic coupling to be measured.
front=remove(front,[pin(-61,y,-1,1.9,5) for y in [66.,70.,74.]])
add('A01_Face',front)
for i,x in enumerate(KEY_X):
 cap=pin(x,KEY_Y,2.7,13.6,1.4).union(pin(x,KEY_Y,-1.6,KEY_OD,4.5).edges('<Z').fillet(1.25))
 add('K0'+str(i+1)+'_Button',cap,'key',turn=True)
carrier=box(0,KEY_Y,KEY_SEAT,102.,16.,2.4,3)
carrier=remove(carrier,[pin(x,KEY_Y,9,2.9,6) for x in keyposts]+[box(x+dx,KEY_Y,9,SW_SLOT_W,7.2,6) for x in KEY_X for dx in [-SW_SLOT_PITCH/2,SW_SLOT_PITCH/2]])
add('K05_Keyplate',carrier)
for i,(x,y) in enumerate(holders):
 side=1 if x>0 else -1
 tab=box(54*side,y,8.2,14,8.,2.4,1.6).cut(pin(x,y,7,2.9,6))
 add('T0'+str(i+1)+'_Keeper',tab)
# Shutter prints flat upside down, grip facing up.
slide=box(-33.45+10,CAM_Y,2.95,27.9,20.5,1.6,1.2)
# Neutral centre -23.45, edges -37.4 to -9.5, guide limits shift -0.25 to +20.25.
slide=slide.union(face(-34.25,CAM_Y,-2.6,4.8,7.0,5.9,1.1,.6))
add('S01_Shutter',slide,'graphite',turn=True)
lid=box(-13.45,CAM_Y,4.95,54.5,26,1.6,1.5).cut(pin(0,CAM_Y,4,19.6,4))
add('S02_TrackLid',lid,'graphite')
camshim=box(0,CAM_Y,6.75,24.6,23.6,7.6,2.).cut(pin(0,CAM_Y,6,19.6,10))
add('S03_CameraShim',camshim,'graphite')
# Rear cup. The corner recesses let 12 mm screws pass through only 5 mm of the rear pillars.
back=frame(SPLIT,DEPTH-SPLIT,False)
back=merge(back,[pin(x,y,SPLIT,10.4,DEPTH-1-SPLIT) for x,y in corners])
back=remove(back,[pin(x,y,SPLIT-1,3.5,10) for x,y in corners]+[pin(x,y,SPLIT+5,6.9,DEPTH) for x,y in corners])
# Board turned clockwise. Components point toward the front; USB Type-C exits left.
boardholes=[(P4_X+dy,P4_Y+P4_W/2-3.5-dx) for dx in (0,P4_DX) for dy in (-P4_DY/2,P4_DY/2)]
back=merge(back,[pin(x,y,56,6.8,7) for x,y in boardholes])
back=remove(back,[pin(x,y,55,PILOT25,8.2) for x,y in boardholes])
back=back.cut(slot(-72,91,43,12,48,15,2.5))
# Pouch dummy only. Internal well 65 x 96. Rear lips and cable exit.
for x in [-2.,65.]: back=back.union(box(x,70,51,2,99,12,.75))
for y in [21.,119.]:
 for x in (12.,51.): back=back.union(box(x,y,51.,29,2,12,.7))
# Rear vents. No screw/hole faces the battery pocket.
for x in (-49,-42,-35,-28,-21,-14):
 for y in (20.,119.):back=back.cut(box(x,y,59,3.2,11,8,1.56))
# Right speaker, pilot charger opening, touch recess.
back=remove(back,[bore(69,76+3.8*i,30+3.8*j,2.2,7,(1,0,0)) for i in range(-3,4) for j in range(-2,3) if i*i+j*j<12])
back=back.cut(slot(72,38,29.6,12,14.,8.,2.4))
back=back.cut(across(-29,H-2.25,16,25.,1.7,22.,2))
back=back.cut(bore(-29,H-.3,27.,18.,1.).cut(bore(-29,H-.4,27.,16.,1.5)))
# Open cable path to deck. Two base screws accessible with the case open.
back=back.cut(across(0,1,18,18.,7.,7.,1.8))
for x in [-39,39]:back=back.cut(bore(x,-2,35,3.6,8))
add('A02_Rear',back,turn=True)
# Wedge on horizontal light deck. Underside and floor meet exactly with no air gap.
deck=box(0,36,10,138,84,2.6,13)
top=DEPTH*cos(A)-.25
wedge=wp('YZ',origin=(-54,0,0)).polyline([(.3,12.1),(top,12.1),(top,HEIGHT-top*tan(A)),(.3,HEIGHT-.3*tan(A))]).close().extrude(108)
wedge=wedge.edges('|Z').fillet(3.5)
deck=deck.union(wedge)
for x in [-39,39]:
 deck=deck.cut(world(bore(x,-30,35,3.6,33))).cut(world(bore(x,-34,35,7.6,29.8)))
deck=deck.cut(world(across(0,-11,18,18,30,7,1.8)))
holes=[(x,y) for x in (-43,43) for y in (21,49)]
deck=remove(deck,[pin(x,y,9,PILOT25,6.6) for x,y in holes])
add('B01_Saddle',deck,ground=True)
diff=box(0,35.5,0,134,81,10,12)
diff=diff.cut(box(0,35.5,1.4,134-DIFF_WALL*2,81-DIFF_WALL*2,11,12-DIFF_WALL))
for x,y in holes:
 diff=diff.union(pin(x,y,1.1,9.8,8.9))
 diff=diff.cut(pin(x,y,-1,2.9,13)).cut(pin(x,y,-1,6.0,3.5))
add('B02_Diffuser',diff,'milk',True)
# Same cut-outs on a light trial frame: screen and control alignment without the 3D shells.
trial=box(0,70,0,124,135,2.6,9)
trial=bevel_camera(remove(trial,openings(-1,6)))
for x in keyposts:
 trial=trial.union(pin(x,KEY_Y,2,7.6 if x else 5.6,KEY_SEAT-2)).cut(pin(x,KEY_Y,3.9,PILOT25,8))
for x,y in holders:trial=trial.union(box((1 if x>0 else -1)*48.85,y,2,4.3,16,3.8,.8))
add('F01_Gauge',trial,only=True)
for j,wall in enumerate([1.,1.2,1.5]):
 coupon=box(0,0,0,54,19,wall).union(box(0,-8.8,0,54,1.4,10))
 for i in range(j+1):coupon=coupon.cut(pin(-23+5*i,-5, -1,2.4,5))
 add('F0'+str(j+2)+'_Light'+str(int(wall*10)),coupon,'milk',True,only=True)
# Plate to check hole pattern on the board without consuming a whole back.
p4g=box(P4_X,P4_Y,0,P4_H,P4_W,2,2).cut(box(P4_X,P4_Y, -1,P4_H-16,P4_W-16,4,2))
p4g=remove(p4g,[pin(x,y,-1,3.1,5) for x,y in boardholes])
add('F05_P4Gauge',p4g,only=True)
# Space claims only; connector heights/offsets are provisional. Never print the refs as parts.
epd=box(EPD_X,EPD_Y,5.8,103.,78.5,1.6,1.4)
ref('R01_ScreenPCB',epd,'pcb')
ref('R02_Glass',box(EPD_X,EPD_Y,3.85,91.,77.,1.95,1.2),'paper')
ref('R03_ScreenHeader',box(-22,30.4,7.4,24,6.8,11,.5),'port')
ref('R04_Lens',pin(0,CAM_Y,5.35,13,9.2),'port')
ref('R05_Camera',box(0,CAM_Y,14.55,25,24,2,1),'pcb')
ref('R06_Indicator',pin(21,CAM_Y,-.15,3,6),'led')
for i,x in enumerate(KEY_X):
 ref('R1'+str(i)+'_Switch',box(x,KEY_Y,6.8,6,6,3.5,.25).union(pin(x,KEY_Y,4.3,3.5,3)),'port')
board=box(P4_X,P4_Y,54.4,P4_H,P4_W,1.6,2.5)
board=remove(board,[pin(x,y,53.5,2.9,4) for x,y in boardholes])
ref('R20_P4',board,'pcb')
ref('R21_Headers',box(-9.8,81,42.4,5.2,50.8,12,.3),'port')
ref('R22_RJ45',box(-51,36,38.4,16,22,16,.8),'metal')
ref('R23_USB',box(-27,34,39.4,16,19,15,.8),'metal')
for j,y in enumerate([101,83]):ref('R2'+str(j+4)+'_USB_C',box(-60,y,50.,8,9.4,4.4,.75),'metal')
ref('R26_P4Chip',box(-37,77,50.4,20,20,4,1.3),'port')
ref('R30_CellDummy',box(31.5,70,51.,60,90,9,3),'battery')
ref('R31_Charger',box(57.7,38,35,24.4,17,1.6,.5),'pcb')
ref('R32_Input',box(68.4,38,31.2,8.4,9.6,3.8,.55),'metal')
ref('R33_Speaker',slot(64.,76,17.,11,40,26,4),'port')
ref('R34_Touch',across(-29,136.95,19.,22.,3.,16.,1.),'touch')
for n,(x,y,w,h) in enumerate([(0,4.7,100,10),(-57,38,10,50),(57,38,10,50)]):
 ref('R4'+str(n)+'_Strip',box(x,y,9.65,w,h,.35),'pcb',True)
for j in range(12):
 x,y=( (j-2.5)*100/6,4.7) if j<6 else (-57 if j<9 else 57,38+(j%3-1)*50/3)
 ref('R5'+str(j).zfill(2)+'_LED',box(x,y,7.85,5.,5.,1.8,.35),'emit',True)
palette={'body':'#F2E7D5','key':'#E5D5BC','graphite':'#464845','milk':'#FFE9B0','pcb':'#257268','paper':'#DADFD4','port':'#36484C','metal':'#ACB7B6','led':'#9F412F','battery':'#A0B8B6','touch':'#C65742','emit':'#FFD684'}
def data(s):
 b=s.val().BoundingBox()
 return [round(v,3) for v in [b.xlen,b.ylen,b.zlen]]
def color(kind):
 v=palette[kind];return cq.Color(*(int(v[i:i+2],16)/255 for i in [1,3,5]))
def stl(s,path):
 s.val().exportStl(str(path),tolerance=.045,angularTolerance=.105,relative=False,parallel=True)
def zup(s):
 b=s.val().BoundingBox()
 return s.translate((-(b.xmax+b.xmin)/2,-(b.ymax+b.ymin)/2,-b.zmin))
asm=cq.Assembly(name='DeskP4_Fit01')
prt=cq.Assembly(name='DeskP4_Parts')
report={}; inspection={}
for name,(obj,kind,oriented,only) in parts.items():
 assert len(obj.solids().vals())==1 and obj.val().isValid(), name
 stl(zup(oriented),out/'STL'/(name+'.stl'))
 report[name]={'role':kind,'print_dims':data(oriented),'cc':round(obj.val().Volume()/1000,3),'trial':only}
 if only:continue
 prt.add(obj,name=name,color=color(kind))
 asm.add(obj,name=name,color=color(kind))
 stl(obj,out/'mesh'/(name+'.stl'))
for name,(obj,kind) in refs.items():
 assert len(obj.solids().vals())==1 and obj.val().isValid(), name
 asm.add(obj,name=name,color=color(kind))
 stl(obj,out/'mesh'/(name+'.stl'))
 report[name]={'role':kind,'dim':data(obj)}
print('Saving assembly',flush=True)
asm.export(str(out/'CAD/DeskP4_layout.step'))
prt.export(str(out/'CAD/DeskP4_shell.step'))
meta={'palette':palette,'parts':report,'angle':ANGLE,'lift':HEIGHT,'screen':[ex,ey,3.84],'body':[W,H,DEPTH]}
(out/'CAD/manifest.json').write_text(json.dumps(meta,indent=2))
if '--skip-check' in sys.argv:sys.exit()
# Exact solids, not just axis-aligned boxes. Contact alone has zero volume.
from itertools import combinations
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
act={n:p[0].val() for n,p in parts.items() if not p[3]}
act.update({n:p[0].val() for n,p in refs.items()})
bb={n:v.BoundingBox() for n,v in act.items()}
def intersect(a,b):
 q=BRepAlgoAPI_Common(a.wrapped,b.wrapped)
 if not q.IsDone():raise ValueError("OCC intersection failed")
 return sum(i.Volume() for i in cq.Shape.cast(q.Shape()).Solids())
tested=0
for a,b in combinations(act,2):
 if any(getattr(bb[a],ax+'max')<=getattr(bb[b],ax+'min')+1e-5 or getattr(bb[b],ax+'max')<=getattr(bb[a],ax+'min')+1e-5 for ax in 'xyz'):continue
 vol=intersect(act[a],act[b]);tested+=1
 if vol>0.001:inspection[a+' / '+b]=round(vol,5);print('CLASH',a,b,vol,flush=True)
for shift in [10.,20.]:
 s=act['S01_Shutter'].translate((shift,0,0))
 for n in ('A01_Face','S02_TrackLid','R04_Lens','R05_Camera'):
  vol=intersect(s,act[n]);tested+=1
  if vol>0.001:inspection['slider '+str(shift)+' / '+n]=vol
print('intersections evaluated',tested,'conflicts',inspection,flush=True)
(out/'CAD/checks.json').write_text(json.dumps(dict(valid_parts=len(parts),objects=len(act),pairs=len(list(combinations(act,2))),boolean_checks=tested,interferences_mm3=inspection),indent=2))

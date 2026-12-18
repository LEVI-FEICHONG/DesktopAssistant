# -*- coding:utf-8 -*-
"""Validate binary STL topology and export standard, unpacked-object 3MF plates.
Coordinates are mm. No slicer profiles or hidden machine commands."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
import json
from xml.etree import ElementTree as ET
parts=json.loads(Path('CAD/manifest.json').read_text())['parts']
names={k.split('_')[0]:k for k,v in parts.items() if 'trial' in v}
meshes={}
checks={}
def load(n):
 path=Path('STL',names[n]+'.stl')
 with open(path,'rb') as f:
  f.seek(80);N=int.from_bytes(f.read(4),'little')
  d=np.fromfile(f,dtype=[('norm','<f4',3),('t','<f4',(3,3)),('attr','<u2')],count=N)
 tri=d['t'].astype(float)
 assert tri.shape[0]==N and np.isfinite(tri).all()
 vert,idx=np.unique(tri.reshape((-1,3)),axis=0,return_inverse=True)
 face=idx.reshape((-1,3))
 e=np.concatenate([face[:,i] for i in [[0,1],[1,2],[2,0]]])
 def group(x):return np.unique(x,axis=0,return_counts=True)
 und,co=group(np.sort(e,axis=1))
 direc,cd=group(e)
 a,b,c=tri[:,0],tri[:,1],tri[:,2]
 areas=np.linalg.norm(np.cross(b-a,c-a),axis=1)
 vol=np.sum(np.cross(a,b)*c)/6
 stats={'tris':N,'unique_edges':len(und),'bad_edges':int(np.sum(co!=2)),'winding_issues':int(np.sum(cd!=1)),'degenerate':int((areas<1.e-10).sum()),'vol_mm3':round(float(vol),3)}
 checks[n]=stats
 print(n,stats,flush=True)
 assert vol>0 and vert[:,2].min()>-1e-4
 meshes[n]=(vert,face)
for n in names:load(n)
Path('CAD/topology.json').write_text(json.dumps(checks,indent=2))
assert all(not (v['bad_edges'] or v['winding_issues'] or v['degenerate']) for v in checks.values())
CT='<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
REL='<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
def plate(label,items):
 xml=['<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><metadata name="Title">DeskP4 - '+label+'</metadata><resources>']
 build=[];hulls=[]
 for i,(code,x,y) in enumerate(items,1):
  vs,fs=meshes[code];x+=154;y+=154
  mn=vs.min(axis=0)+[x,y,0];mx=vs.max(axis=0)+[x,y,0]
  assert (mn[:2]>5).all() and (mx[:2]<304).all(), (label,code,mn,mx)
  for prev,l,h in hulls:
   assert (mn[:2]>h[:2]+3).any() or (l[:2]>mx[:2]+3).any(), (label,code,prev)
  hulls.append((code,mn,mx))
  xml.append(f'<object id="{i}" name="{names[code]}" type="model"><mesh><vertices>')
  xyz=vs.astype('f').astype(str)
  xml.extend('<vertex x="'+a+'" y="'+b+'" z="'+c+'"/>' for a,b,c in xyz)
  xml.append('</vertices><triangles>')
  xml.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a,b,c in fs)
  xml.append('</triangles></mesh></object>')
  build.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {x} {y} 0"/>')
 xml.extend(['</resources><build>',*build,'</build></model>'])
 path=Path('3MF',label+'.3mf')
 with ZipFile(path,'w',ZIP_DEFLATED,compresslevel=6) as z:
  z.writestr('[Content_Types].xml',CT);z.writestr('_rels/.rels',REL);z.writestr('3D/3dmodel.model',''.join(xml))
 with ZipFile(path) as z:
  assert not z.testzip()
  root=ET.fromstring(z.read('3D/3dmodel.model'));assert len(root.findall('.//{*}object'))==len(items)==len(root.findall('.//{*}item'))
 print(label,'OK',len(items),'parts')
keys=[('K0'+str(i+1),-30+20*i,-90) for i in range(4)]+[('K05',0,-65)]
plate('00_Check_PLA',[('F01',-34,19),('F05',67,19)]+keys)
plate('01_Optics_Milky',[('F0'+str(i+2),0,-26+26*i) for i in range(3)])
plate('02_Face_PLA',[('A01',0,0)]+[('T0'+str(i+1),-30+20*i,84) for i in range(4)])
plate('03_Rear_PLA',[('A02',0,0)])
plate('04_Saddle_PLA',[('B01',0,0)])
plate('05_Diffuser_Milky',[('B02',0,0)])
plate('06_Shutter_Black',[('S01',-49,0),('S02',0,0),('S03',49,0)])
plate('07_Keys_Spare_PLA',[(n,x,y+77) for n,x,y in keys])

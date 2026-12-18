"""Regenerate a standalone bench tool from all reachable C++ states and real screen bytes."""
from pathlib import Path
import sys, json, base64, tempfile, subprocess
project=Path(__file__).resolve().parents[1]
outfile=Path(sys.argv[1]) if len(sys.argv)>1 else project/'DeskP4.html'
graph={}; pool={}; images=[]; by_img={}
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(project/'main'),str(project/'tests/host.cpp'),str(project/'main/screen.cpp'),'-o',str(d/'host')],check=True)
    data=subprocess.check_output([str(d/'host'),tmp]).decode()
    for line in data.splitlines():
        key,page,pos,phase,note,a,b,c,stars,*moves=map(int,line.split())
        frame=(d/(str(key)+'.bin')).read_bytes()
        assert len(frame)==15000
        if frame not in by_img:
            by_img[frame]=len(images)
            rows=[]
            for y in range(300):
                row=frame[y*50:y*50+50]
                n=pool.setdefault(row,len(pool))
                rows+=list(n.to_bytes(2,'little'))
            images.append(base64.b64encode(bytes(rows)).decode())
        graph[key]=dict(page=page,pos=pos,phase=phase,note=note,t=[a,b,c],stars=stars,move=moves,img=by_img[frame])
assert all(dest in graph for v in graph.values() for dest in v['move'])
template=(project/'web/template.html').read_text()
for k,s in {'GRAPH':json.dumps(graph,separators=(',',':')),'STRIPS':base64.b64encode(b''.join(pool.keys())).decode(),'FRAMES':json.dumps(images),'JS':(project/'web/app.js').read_text(),'CSS':(project/'web/app.css').read_text()}.items():
    template=template.replace('@@'+k+'@@',s)
assert '@@' not in template
outfile.write_text(template)
print(len(images),'frames,',len(pool),'unique lines,',outfile.stat().st_size,'bytes')

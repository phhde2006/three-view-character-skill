"""Measure finite chords and air gaps in a closed binary STL. Coordinates in mm."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np

STL=np.dtype([('n','<f4',3),('p','<f4',(3,3)),('attribute','<u2')])

def regions(source,boxes):
    """Read bounded regions once. Keep only triangles whose AABB touches a probe box."""
    out={k:[] for k in boxes}
    h=hashlib.sha256()
    with Path(source).open('rb') as f:
        header=f.read(84)
        n=int.from_bytes(header[80:],'little')
        if not n or Path(source).stat().st_size!=84+n*50:raise ValueError('Expected a nonempty binary STL')
        h.update(header)
        for i in range(0,n,120000):
            block=np.fromfile(f,STL,min(120000,n-i))
            h.update(block.tobytes())
            t=block['p']
            if not np.isfinite(t).all():raise ValueError('Nonfinite triangle')
            mn,mx=t.min(1),t.max(1)
            for k,(lo,hi) in boxes.items():
                ix=np.all((mn<=hi)&(mx>=lo),1)
                if ix.any():out[k].append(t[ix].copy())
    return {k:np.vstack(v).astype(float) if v else np.empty((0,3,3)) for k,v in out.items()},h.hexdigest()

def intersections(t,a,b):
    """Moller-Trumbore intersections, sorted by distance from A along segment AB."""
    vec=b-a
    length=np.linalg.norm(vec)
    if not np.isfinite(length) or length<=1e-7:raise ValueError('Bad chord')
    lo=np.minimum(a,b);hi=np.maximum(a,b)
    u=t[((t.min(1)<=hi)&(t.max(1)>=lo)).all(1)]
    e1=u[:,1]-u[:,0];e2=u[:,2]-u[:,0]
    p=np.cross(vec,e2)
    dot=lambda x,y:np.einsum('ij,ij->i',x,y)
    det=dot(e1,p)
    ok=np.abs(det)>1e-12
    inv=np.divide(1,det,out=np.zeros_like(det),where=ok)
    s=a-u[:,0];q=np.cross(s,e1)
    x=dot(s,p)*inv;y=q@vec*inv;dist=dot(e2,q)*inv
    ok &= (x>=-1e-9)&(y>=-1e-9)&(x+y<=1+1e-9)&(dist>0)&(dist<1)
    d=np.sort(dist[ok]*length)
    return d[np.r_[True,np.diff(d)>1e-5]] if d.size else d

def measure(t,entry):
    # Endpoint or midpoint classification is provided by the caller.
    a,b=np.asarray(entry['points'],float)
    d=intersections(t,a,b)
    if entry['mode']=='gap':
        if not entry.get('endpoints_inside',False):raise ValueError('Verify both endpoints inside material first')
        value=float(np.diff(d.reshape(-1,2),axis=1).sum()) if len(d)%2==0 else None
    elif entry['mode']=='chord':
        if not entry.get('center_inside',False):raise ValueError('Verify the chord midpoint inside material first')
        center=np.linalg.norm(b-a)/2
        before=d[d<center];after=d[d>center]
        value=float(after[0]-before[-1]) if len(before) and len(after) else None
    else:raise ValueError('Expected chord or gap')
    return {**entry,'crossings_mm':d.tolist(),'value_mm':value}

def run(path,items):
    boxes={}
    for r in items:
        p=np.asarray(r['points'],float)
        if p.shape!=(2,3) or not np.isfinite(p).all():raise ValueError('Two finite 3D points required')
        k=r['region']
        low,high=boxes.get(k,(np.full(3,np.inf),np.full(3,-np.inf)))
        boxes[k]=[np.minimum(low,p.min(0)-.01),np.maximum(high,p.max(0)+.01)]
    if not boxes:raise ValueError('No probes')
    t,sha=regions(path,boxes)
    return dict(stl_sha256=sha,probes=[measure(t[r['region']],r) for r in items])
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stl',type=Path);cli.add_argument('probes',type=Path);cli.add_argument('output',type=Path)
    a=cli.parse_args()
    if a.output.exists():raise FileExistsError(a.output)
    result=run(a.stl,json.loads(a.probes.read_text(encoding='utf-8-sig')))
    with a.output.open('x',encoding='utf8') as f:json.dump(result,f,indent=2,allow_nan=False)

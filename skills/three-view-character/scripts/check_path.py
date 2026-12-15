"""Background Blender test of triangle pairs across discrete assembly poses. No scene changes."""
from pathlib import Path
import numpy as np,sys,json,gc
from mathutils.bvhtree import BVHTree

def read_mesh(path):
    with np.load(path,allow_pickle=False) as z:v,f=z['v'],z['f']
    if v.ndim!=2 or f.ndim!=2 or v.shape[1]!=3 or f.shape[1]!=3 or not np.isfinite(v).all() or f.dtype.kind not in 'iu' or f.min()<0 or f.max()>=len(v):raise ValueError('Invalid mesh')
    return v,f

def crop(v,f,lo,hi):
    pieces=[]
    for i in range(0,len(f),80000):
        sub=f[i:i+80000]
        p=v[sub]
        hit=((p.max(1)>=lo)&(p.min(1)<=hi)).all(1)
        if hit.any():pieces.append(sub[hit])
    if not pieces:return None
    ids,idx=np.unique(np.vstack(pieces),return_inverse=True)
    return v[ids],idx.reshape(-1,3)

def tree(mesh):
    p,f=mesh
    return BVHTree.FromPolygons(p.tolist(),f.tolist(),all_triangles=True,epsilon=0.0)

def detect(fixed,moving,offsets):
    vec=np.asarray(offsets,float)
    if vec.ndim!=2 or vec.shape[1]!=3 or len(vec)==0 or not np.isfinite(vec).all():raise ValueError('Invalid offsets')
    v,f=moving
    lo=v.min(0)+np.minimum(vec.min(0),0);hi=v.max(0)+np.maximum(vec.max(0),0)
    static=crop(*fixed,lo,hi)
    if static is None:return [0]*len(vec)
    bv=tree(static)
    low,high=static[0].min(0),static[0].max(0)
    moving=crop(v,f,low-vec.max(0),high-vec.min(0))
    if moving is None:return [0]*len(vec)
    v,f=moving
    res=[]
    for shift in vec:
        sub=crop(v,f,low-shift,high-shift)
        res.append(len(bv.overlap(tree((sub[0]+shift,sub[1])))) if sub else 0)
    return res

def main(config,dest):
    cfg=json.loads(config.read_text(encoding='utf8'))
    if dest.exists():raise FileExistsError(dest)
    records=[]
    for case in cfg:
        for fixed in case['fixed']:
            a=read_mesh(config.parent/(fixed+'.npz'))
            for moving in case['moving']:
                b=read_mesh(config.parent/(moving+'.npz'))
                counts=detect(a,b,case['offsets_mm'])
                print(fixed,moving,counts,flush=True)
                records.append(dict(fixed=fixed,moving=moving,offsets_mm=case['offsets_mm'],intersection_pairs=counts))
                del b
            del a
            gc.collect()
    ok=bool(records) and all(not any(r['intersection_pairs']) for r in records)
    with dest.open('x',encoding='utf8') as f:json.dump(dict(passed=ok,tests=records),f,indent=2)
    if not ok:raise RuntimeError('Assembly motion rejected')
if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    main(Path(args[0]),Path(args[1]))

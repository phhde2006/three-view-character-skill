"""Cut a closed triangular mesh at an axis plane and add matching D keys. Units are millimeters."""
from pathlib import Path
import sys,json,argparse
import numpy as np
import manifold3d as mf
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from fit_coupon import profile
def edges(f,mask):
    for start in range(0,len(f),200000):
        fg=f[start:start+200000]
        a=fg.ravel()
        b=fg[:,[1,2,0]].ravel()
        ok=(mask[a]==mask[b]) & (a<b)
        yield np.stack((a[ok],b[ok]),1)
def cc(v,f,mask):
    ed=np.concatenate(list(edges(f,mask)))
    A=coo_matrix((np.ones(len(ed),'u1'),ed.T),shape=(len(v),)*2)
    n,idx=connected_components(A,directed=False)
    del A,ed
    return idx
def select(v,f,joint):
    ax,s,a=(joint[k] for k in ('axis','sign','at'))
    test=(v[:,ax]-a)*s>0
    labels=cc(v,f,test)
    nearest=np.argmin(np.sum((v-np.asarray(joint['anchor'],'f'))**2,axis=1))
    if not test[nearest]:raise ValueError('Choose a seed on the detachable side')
    sel=labels==labels[nearest]
    groups=cc(v,f,sel)
    main=np.argmax(np.bincount(groups[~sel]))
    mobile=groups!=main
    # A hair curl can pass through a section more than once. The cap must
    # include every nested loop, even if a thin tip is not a connected shell
    # on that side of the plane.
    from matplotlib.path import Path as Region
    cross=test[f].sum(1,dtype='i1')
    tri=f[(cross!=0)&(cross!=3)]
    arcs={};points={}
    for t in tri:
        pair={}
        for i in range(3):
            b,c=t[i],t[(i+1)%3]
            if test[b]==test[c]:continue
            key=(min(b,c),max(b,c))
            pair[bool(test[b])]=key
            p,q=v[[b,c]].astype(float)
            points[key]=np.delete(p+(q-p)*(a-p[ax])/(q[ax]-p[ax]),ax)
        arcs[pair[True]]=pair[False]
    loops=[]
    while arcs:
        i=next(iter(arcs));loop=[]
        while i in arcs:loop.append(i);i=arcs.pop(i)
        assert i==loop[0]
        loops.append(loop)
    for _ in range(3):
        outer=[Region([points[i] for i in loop]) for loop in loops if mobile[loop[0][0]]!=mobile[loop[0][1]]]
        for loop in loops:
            b,c=loop[0]
            if mobile[b]==mobile[c] and any(p.contains_point(points[loop[0]]) for p in outer):
                j=b if test[b]!=mobile[b] else c
                mobile[labels==labels[j]]=test[j]
    return mobile
def pin_coords(key,radius,flip):
    return profile(key[2],radius-key[2])+np.asarray(key[:2])
def cut(v,f,sel,joint):
    ax,s,a=(joint[k] for k in ('axis','sign','at'))
    rem=[(ax+1)%3,(ax+2)%3]
    if s<0:rem=rem[::-1]
    a=float(np.float32(a))
    def p3(q,h=0):
        p=np.zeros((len(q),3),'f')
        p[:,ax]=a+s*h
        p[:,rem]=q
        return p
    count=sel[f].sum(1,dtype='i1')
    cross=f[(count>0)&(count<3)]
    if not np.all(sel[cross]==((v[cross,ax]-a)*s>0)):raise ValueError('Inconsistent cut')
    edge={};points=[];arcs={}
    cutfaces=[[],[]]
    for tri in cross:
        polys=[[],[]]
        for i in range(3):
            m,n=int(tri[i]),int(tri[(i+1)%3])
            side=int(sel[m]);polys[side].append(m)
            if sel[m]==sel[n]:continue
            key=(min(m,n),max(m,n))
            if key not in edge:
                p,q=v[list(key)].astype(float)
                x=p+(q-p)*(a-p[ax])/(q[ax]-p[ax])
                edge[key]=len(v)+len(points)
                points.append(x[rem])
            for poly in polys:poly.append(edge[key])
        for k,poly in enumerate(polys):
            for i in range(1,len(poly)-1):cutfaces[k].append([poly[0],poly[i],poly[i+1]])
        for u,t in zip(polys[1],polys[1][1:]+polys[1][:1]):
            if min(u,t)>=len(v):arcs[u-len(v)]=t-len(v)
    points=np.asarray(points,'f')
    assert len(np.unique(points,axis=0))==len(points)==len(arcs),'coincident cut points'
    contours=[]
    while arcs:
        i=next(iter(arcs));loop=[]
        while i in arcs:loop.append(i);i=arcs.pop(i)
        assert i==loop[0]
        contours.append(np.array(loop))
    print('cut',joint['name'],len(points),len(contours),flush=True)
    results=[]
    for side in (0,1):
        orig=f[count==(3*side)]
        ids=np.where(sel==bool(side))[0]
        idx=np.empty(len(v)+len(points),'i4')
        idx[ids]=np.arange(len(ids))
        idx[len(v):]=np.arange(len(points))+len(ids)
        vv=[v[ids],p3(points)]
        ff=[idx[orig],idx[np.asarray(cutfaces[side])]]
        loops=[x+len(ids) for x in contours]
        for key in joint['keys']:
            radius=key[2]+(0 if side else key[4])
            depth=key[3]+(0 if side else .25)
            q=pin_coords(key,radius,s<0)
            if s<0:q=q[:,::-1][::-1]
            start=sum(len(b) for b in vv);n=len(q)
            ii=np.arange(n)+start;nn=np.roll(ii,-1)
            loops.append(ii[::-1])
            vv.extend([p3(q),p3(q,-depth),p3([q.mean(0)],-depth)])
            faces=np.vstack((np.stack((ii,ii+n,nn),1),np.stack((nn,ii+n,nn+n),1),np.stack((ii+n,np.full(n,start+n*2),nn+n),1)))
            ff.append(faces if side else faces[:,::-1])
        vv=np.concatenate(vv)
        poly=[vv[x][:,rem].astype('d') for x in loops]
        cap=np.concatenate(loops)[mf.triangulate(poly,epsilon=1e-9,allow_convex=False)]
        ff.append(cap[:,::-1] if side else cap)
        caparea=np.cross(vv[cap[:,1]].astype(float)-vv[cap[:,0]],vv[cap[:,2]].astype(float)-vv[cap[:,0]])[:,ax]*s
        bad=(caparea<=1e-11).sum()
        print('cap',side,len(cap),bad,caparea.min(),flush=True)
        if bad:raise ValueError('Inverted cap')
        results.append((vv,np.vstack(ff).astype('i4')))
    return results

def validate(vertices,faces):
    if vertices.ndim!=2 or vertices.shape[1]!=3 or faces.ndim!=2 or faces.shape[1]!=3:raise ValueError('Need (N,3) vertices and indexed triangles')
    if not np.isfinite(vertices).all() or faces.dtype.kind not in 'iu' or faces.min()<0 or faces.max()>=len(vertices):raise ValueError('Invalid mesh')
    solid=mf.Manifold(mf.Mesh(np.ascontiguousarray(vertices,'f4'),np.ascontiguousarray(faces,'u4')))
    if solid.status()!=mf.Error.NoError or solid.num_tri()!=len(faces) or solid.volume()<=0 or len(solid.decompose())!=1:raise ValueError('Expected one oriented closed manifold')
    return solid

def build(mesh,config,out):
    if out.exists():raise FileExistsError(out)
    with np.load(mesh,allow_pickle=False) as a:v,f=a['v'],a['f']
    if v.dtype!=np.float32:raise ValueError('Expected float32 coordinates')
    j=json.loads(config.read_text(encoding='utf8'))
    if j['axis'] not in (0,1,2) or j['sign'] not in (-1,1):raise ValueError('Invalid axis or sign')
    for x,y,r,h,c in j['keys']:
        if not np.isfinite([x,y,r,h,c]).all() or not 0<c<r or not h>0:raise ValueError('Check key dimensions')
    validate(v,f)
    mask=select(v,f,j)
    if mask.all() or not mask.any():raise ValueError('Plane missed part or anchor')
    pairs=cut(v,f,mask,j)
    solids=[validate(x,y) for x,y in pairs]
    if abs((solids[0]^solids[1]).volume())>1e-4:raise ValueError('Interference in closed pose')
    out.mkdir(parents=True)
    for name,(x,y) in zip(('socket','pin'),pairs):np.savez(out/(name+'.npz'),v=x,f=y)
    print('Check local self intersections, insertion direction, and print tolerance before use.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mesh',type=Path);p.add_argument('config',type=Path);p.add_argument('dest',type=Path)
    a=p.parse_args()
    build(a.mesh,a.config,a.dest)

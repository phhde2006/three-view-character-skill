"""Generate D-profile pin and socket test pieces. All inputs are millimeters."""
import argparse,json,math
from pathlib import Path
import manifold3d as mf
import numpy as np

def profile(radius,delta=0):
    if radius<=0 or delta<0:raise ValueError('Bad radius or clearance')
    ang=np.linspace(0,2*np.pi,48,endpoint=False)
    r=radius+delta
    flat=.72*radius+delta
    p=np.stack((np.minimum(r*np.cos(ang),flat),r*np.sin(ang)),1)
    return p[(p[:,0]<flat-1e-7)|(np.abs(p[:,1])>=.64*r)]

def write(name,m):
    if m.is_empty() or m.status()!=mf.Error.NoError:raise ValueError(name)
    mesh=m.to_mesh()
    p=mesh.vert_properties[:,:3][mesh.tri_verts]
    n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    length=np.linalg.norm(n,axis=1)
    if length.min()<=1e-10:raise ValueError('Degenerate face')
    a=np.zeros(len(p),dtype=[('n','<f4',3),('v','<f4',(3,3)),('attr','<u2')])
    a['v']=p;a['n']=n/length[:,None]
    with name.open('xb') as f:
        f.write(b'D-profile fit coupon / millimeters'.ljust(80,b' ')+len(p).to_bytes(4,'little'))
        a.tofile(f)
    b=np.fromfile(name,dtype=a.dtype,offset=84)
    assert np.array_equal(a,b)
    return dict(file=name.name,triangles=len(p),components=len(m.decompose()))

def build(items,dest):
    if not items:raise ValueError('Empty job')
    dest.mkdir(exist_ok=False,parents=True)
    results=[]
    for i,spec in enumerate(items,1):
        r,h,c=[float(spec[k]) for k in ['radius','length','radial_gap']]
        if not all(np.isfinite([r,h,c])) or not 0<c<r or not 0<h<100 or r>100:raise ValueError('Invalid parameters')
        width=2*(r+c+2);base=h+2
        def column(gap,z,length):
            return mf.CrossSection([profile(r,gap)]).extrude(length).translate([0,0,z])
        socket=mf.Manifold.cube([width,width,base],True).translate([0,0,base/2])-column(c,base-h-.25,h+.5)
        peg=mf.Manifold.cube([width,width,2],True).translate([0,0,1])+column(0,1.9,h+.1)
        aligned=peg.rotate([180,0,0]).translate([0,0,base+2])
        collision=abs((socket^aligned).volume())
        if collision>1e-7:raise ValueError('Test pair intersects')
        # Pins point up in the print layout. Rotate the pin block about X to test.
        test=socket+peg.translate([width+3,0,0])
        row=write(dest/('pair_%02d.stl'%i),test)
        if row['components']!=2:raise ValueError('Expected two solids in a pair')
        results.append(dict(**row,**spec,bottom_allowance=.25,interference_mm3=collision))
    with (dest/'pairs.json').open('x',encoding='utf8') as f:json.dump(results,f,indent=2,ensure_ascii=False)
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('config',type=Path);p.add_argument('dest',type=Path)
    a=p.parse_args()
    print(build(json.loads(a.config.read_text(encoding='utf-8-sig')),a.dest))

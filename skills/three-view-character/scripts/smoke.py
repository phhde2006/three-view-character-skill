"""Offline fixture. Use a fresh output directory. No character assets required."""
from pathlib import Path
import json,sys
from split_joint import build
import fit_coupon,section_probe,slice_layers,manifold3d as mf
import numpy as np
root=Path(__file__).resolve().parent.parent
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=False)
s=mf.Manifold.cube((12,12,12),True)
mesh=s.to_mesh()
np.savez(out/'cube.npz',v=mesh.vert_properties[:,:3].copy(),f=mesh.tri_verts)
build(out/'cube.npz',root/'references/joint-example.json',out/'assembly')
probes=[dict(region='pair',mode='chord',center_inside=True,points=[[-12,.14,.05],[12,.14,.05]]),
        dict(region='pair',mode='gap',endpoints_inside=True,points=[[0,.17,.2],[16,.17,.2]])]
fit_coupon.write(out/'pair.stl',s+s.translate([16,0,0]))
layers=slice_layers.inspect(out/'pair.stl',.05)['layers']
assert len(layers)==240 and all(r['loops']==2 and abs(r['area_mm2']-288)<1e-8 for r in layers)
# An open cut through a single triangle must not be mistaken for a contour.
try:
    slice_layers.trace(np.array([[[0.,0.,0.],[1.,0.,1.],[0.,1.,1.]]]),.5)
except ValueError:
    pass
else:
    raise AssertionError('Open contour accepted')
result=section_probe.run(out/'pair.stl',probes)
values=[r['value_mm'] for r in result['probes']]
assert np.allclose(values,[12,4]),values
build_pairs=fit_coupon.build(json.loads((root/'references/fit-example.json').read_text()),out/'coupons')
assert len(build_pairs)==3
for name,offsets in [('motion',[[0,0,.5],[0,0,2],[0,0,12]]),('bad',[[1,0,.3]])]:
    (out/'assembly'/(name+'.json')).write_text(json.dumps([dict(fixed=['socket'],moving=['pin'],offsets_mm=offsets)]))
print('STL chord, gap, three coupon pairs and a keyed split passed',values)

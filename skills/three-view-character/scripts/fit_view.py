"""Lock scale, estimate yaw and horizontal center. Report held-out failures independently."""
from pathlib import Path
import argparse,json
import numpy as np
from scipy.optimize import least_squares

def fit(job):
    scale=float(job['scale'])
    if not np.isfinite(scale) or scale<=0:raise ValueError('Invalid scale')
    start=np.array(job['yaw_center'],float)
    bounds=np.array(job['max_change'],float)
    if start.shape!=(2,) or bounds.shape!=(2,) or not np.isfinite([start,bounds]).all() or np.any(bounds<=0):raise ValueError('Check yaw, center and bounds')
    a=np.asarray(job['observations'],float)
    # x,depth,down in model space relative to the upright origin, u and v in pixels, set ID.
    if a.ndim!=2 or a.shape[1]!=6 or not np.isfinite(a).all():raise ValueError('Need rows of 6 finite values')
    train=a[:,5]==0;hold=a[:,5]==1
    if train.sum()<3 or hold.sum()<2 or not (hold|train).all():raise ValueError('Specify disjoint train and held-out rows')
    if np.unique(a[:,:3],axis=0).shape[0]!=len(a):raise ValueError('Duplicate landmark')
    def error(x):
        c=np.deg2rad(x[0])
        return np.stack([x[1]+scale*(a[:,0]*np.cos(c)+a[:,1]*np.sin(c))-a[:,3],
                         float(job['offset_y'])+scale*a[:,2]-a[:,4]],axis=1)
    result=least_squares(lambda x:error(x)[train,0],start,bounds=(start-bounds,start+bounds),loss='soft_l1',f_scale=10)
    def score(x):
        r=np.linalg.norm(error(x),axis=1)
        return dict(yaw_center=x.tolist(),train=float(r[train].mean()),holdout=float(r[hold].mean()),distances_px=r.tolist())
    before=score(start);after=score(result.x)
    candidate=bool(result.success and np.linalg.matrix_rank(result.jac)==2 and not np.any(result.active_mask)
                   and after['holdout']<before['holdout'] and after['train']<before['train'])
    return dict(original=before,fitted=after,eligible_for_silhouette_test=candidate)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job',type=Path);parser.add_argument('dest',type=Path)
    args=parser.parse_args()
    record=fit(json.loads(args.job.read_text(encoding='utf8')))
    with args.dest.open('x',encoding='utf8') as f:json.dump(record,f,allow_nan=False,indent=2)
    if not record['eligible_for_silhouette_test']:raise SystemExit(2)

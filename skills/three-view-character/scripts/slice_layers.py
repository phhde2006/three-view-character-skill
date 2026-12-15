"""Trace XY loops at layer midpoints on small binary STL coupons, in mm."""
from pathlib import Path
import argparse
import hashlib
import json
import numpy as np
from section_probe import STL


def trace(tri, height):
    # Order both endpoints identically on shared edges, avoiding a snap tolerance.
    below = tri[:, :, 2] < height
    points = np.empty((len(tri), 2, 2))
    for j in range(3):
        k = (j + 1) % 3
        hit = below[:, j] != below[:, k]
        side = below[hit, j].astype(int)
        start, end = tri[hit, j], tri[hit, k]
        up = side[:, None].astype(bool)
        a, b = np.where(up, start, end), np.where(up, end, start)
        t = (height - a[:, 2]) / (b[:, 2] - a[:, 2])
        points[hit, side] = a[:, :2] + t[:, None] * (b[:, :2] - a[:, :2])
    links = {}
    for a, b in points:
        key, value = tuple(a), tuple(b)
        if key == value or key in links:
            raise ValueError(f'Degenerate or branching contour at Z={height}')
        links[key] = value
    loops = []
    while links:
        p = next(iter(links))
        loop = []
        while p in links:
            loop.append(p)
            p = links.pop(p)
        if p != loop[0] or len(loop) < 3:
            raise ValueError(f'Open or inconsistently oriented contour at Z={height}')
        loops.append(np.asarray(loop))
    return loops


def inspect(path, step=.05, callback=None):
    """Iterate only small specimens. Callback receives each raw loop before rounding."""
    if not np.isfinite(step) or step <= 0:
        raise ValueError('Layer height must be positive')
    path = Path(path)
    with path.open('rb') as stream:
        count = int.from_bytes(stream.read(84)[80:], 'little')
        if not count or path.stat().st_size != 84 + 50 * count:
            raise ValueError('Expected binary STL')
        triangles = np.fromfile(stream, STL, count)['p'].astype(float)
    if not np.isfinite(triangles).all():
        raise ValueError('Nonfinite coordinates')
    z = triangles[:, :, 2]
    lower, upper = z.min(1), z.max(1)
    bottom, top = float(lower.min()), float(upper.max())
    if not (0 < (top-bottom)/step <= 100000):
        raise ValueError('Empty height or excessive layer count')
    heights = set(z.flat)
    rows = []
    # Sample the last partial layer at its own midpoint.
    n = int(np.ceil((top-bottom)/step - 1e-10))
    for i in range(n):
        h = (bottom + i*step + min(top, bottom + (i+1)*step)) * .5
        if h in heights:
            h += min(step * 1e-5, (top-h)*.25)
        active = triangles[(lower < h) & (upper > h)]
        loops = trace(active, h)
        signed_area = 0.
        for loop in loops:
            x, y = (loop - loop[0]).T
            signed_area += (x @ np.roll(y, -1) - y @ np.roll(x, -1)) * .5
        row = dict(z_mm=h, loops=len(loops), segments=len(active), area_mm2=abs(signed_area))
        if callback is not None:
            callback(i, n, row, loops)
        rows.append(row)
    with path.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    return dict(stl_sha256=sha, step_mm=step, bounds_mm=[triangles.min((0,1)).tolist(),
                triangles.max((0,1)).tolist()], layers=rows, empty=sum(not r['loops'] for r in rows))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stl', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--step', type=float, default=.05)
    args = cli.parse_args()
    report = inspect(args.stl, args.step)
    with args.output.open('x', encoding='utf8') as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(len(report['layers']), 'layers, empty:', report['empty'])

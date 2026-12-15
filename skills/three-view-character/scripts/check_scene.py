"""Run in background Blender. Never save or change the scene."""
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

def ancestors(obj):
    while obj.parent:
        obj = obj.parent
        yield obj

def flatten(matrix):
    return [list(row) for row in matrix]

def inspect(config):
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    errors, records, hands = [], {}, {}
    def fail(region, reason):
        errors.append(dict(region=region, reason=reason))
    def lookup(role):
        obj=scene.objects.get(config[role])
        if obj is None:
            fail(role, 'object missing')
        return obj
    root, head, hair = (lookup(k) for k in ('root','head','hair'))
    if head and root and root not in ancestors(head):
        fail('head','head is outside character root')
    if head and hair and head not in ancestors(hair):
        fail('hair','missing head ancestor')
    unit=scene.unit_settings.scale_length*1000
    if scene.unit_settings.system=='NONE':
        fail('units','confirm unit scale before reading mm')
    axis={}
    if head and hair:
        z=Vector((0,0,1))
        axis['frame_angle_deg']=math.degrees((head.matrix_world.to_3x3()@z).angle(hair.matrix_world.to_3x3()@z,math.pi))
        offset=head.matrix_world.inverted_safe()@hair.matrix_world.translation
        axis['frame_lateral_mm']=abs(offset.x)*unit*head.matrix_world.to_scale().x
        if axis['frame_angle_deg']>config['max_angle_deg'] or axis['frame_lateral_mm']>config['max_lateral_mm']:
            fail('hair','frame mismatch')
    if root:
        for obj in [root,*root.children_recursive]:
            if obj.get('guide_only',False):
                continue
            mat=obj.matrix_world
            if not all(math.isfinite(x) for row in mat for x in row) or abs(mat.determinant())<1e-10:
                fail(obj.name,'invalid world matrix')
                continue
            row=dict(parent=obj.parent.name if obj.parent else None,world=flatten(mat),local=flatten(obj.matrix_local))
            if obj.parent:
                error=max(abs(x) for r in obj.parent.matrix_world@obj.matrix_local-mat for x in r)
                row['residual']=error
                if error>config['max_matrix_error']:
                    fail(obj.name,'local to world transform mismatch')
            if obj.type=='MESH':
                box=[mat@Vector(v) for v in obj.bound_box]
                row['box_mm']=[[f(p[i] for p in box)*unit for i in range(3)] for f in (min,max)]
                row['vertex_count']=len(obj.data.vertices)
            records[obj.name]=row
    for role in ('left','right'):
        obj=lookup(role)
        if obj is None:continue
        if obj.type!='MESH' or obj.name not in records:
            fail(role,'hand must be a mesh below root')
            continue
        prefix=config['group_prefix']
        expected={prefix+n for n in ('thumb','index','middle','ring','little')}
        groups={g.index:g.name for g in obj.vertex_groups if g.name.startswith(prefix)}
        counts={name:0 for name in groups.values()}
        ambiguous=0
        for v in obj.data.vertices:
            ids=[g.group for g in v.groups if g.group in groups and g.weight>0]
            ambiguous+=int(len(ids)>1)
            for i in ids:counts[groups[i]]+=1
        hands[role]=dict(counts=counts,ambiguous=ambiguous)
        if set(counts)!=expected or not all(counts.values()) or ambiguous:
            fail(role,'five nonempty disjoint inspection groups required')
    if config['left']==config['right']:fail('hands','same mesh for both sides')
    return dict(passed=not errors,errors=errors,limits=config,axis=axis,hands=hands,mm_per_unit=unit,
                objects=records,coverage='Frame check and inspection labels only. Root samples, joints, seams, collisions and printability require separate checks.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('config',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    report=inspect(json.loads(args.config.read_text(encoding='utf-8-sig')))
    with args.output.open('x',encoding='utf8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    print('scene QA',len(report['objects']),report['errors'])
    if not report['passed']:raise RuntimeError('See scene QA report')

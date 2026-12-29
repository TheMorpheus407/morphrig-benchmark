"""MORPHRIG - posing helpers on top of Operative_Rig (Blender).  Semantic units: cm + degrees in character space
(x = left, y = forward, z = up); angles are (pitch forward, lean left, turn left)."""
import bpy, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion, Euler
import mr_skeleton as SK

BL = lambda p: Vector((p[0] * .01, -p[1] * .01, p[2] * .01))
DB = lambda v: Vector((v[0], -v[1], v[2])).normalized()
FN = ('thumb', 'index', 'middle', 'ring', 'pinky')
S = 'c_settings'

FINGERS = {                              # thumb, index, middle, ring, pinky, spread, thumb_opp
 'relax':  (.10, .10, .14, .18, .22, .0, .10), 'open': (-.15, -.18, -.18, -.18, -.18, .55, -.25), 'flat': (-.05, -.15, -.15, -.15, -.15, -.1, -.1), 'splay': (-.3, -.25, -.22, -.22, -.25, 1.0, -.5),
 'fist': (.75, 1.0, 1.0, 1.0, 1.0, -.2, .75), 'soft_fist': (.45, .62, .68, .72, .75, 0, .45), 'claw': (.25, .42, .45, .48, .5, .55, .1), 'point': (.75, -.12, .95, 1.0, 1.0, 0, .6), 'grip_cyl': (.42, .55, .60, .64, .68, .05, .85), 'grip_disc': (.18, .30, .32, .34, .36, .45, .55),
 'pinch': (.35, .48, .52, .30, .26, .05, .85), 'two': (.7, -.12, -.12, .95, 1.0, .5, .7), 'cast': (.0, .02, .10, .26, .36, .55, .0), 'plant': (-.1, -.30, -.30, -.30, -.30, .5, -.35)}

class Pose:
    def __init__(s, rig):
        s.rig = rig; s.pb = rig.pose.bones; s.bones = rig.data.bones; s.vl = bpy.context.view_layer
    def upd(s): s.rig.update_tag(); s.vl.update()
    def setp(s, k, v, b=S): s.pb[b][k] = type(s.pb[b][k])(v)
    def rot(s, bone, a): pb = s.pb[bone]; q = Euler([math.radians(x) for x in a], 'XYZ').to_quaternion(); pb.rotation_quaternion = q
    # ---- body controls -------------------------------------------------------------------
    def cog(s, x=0, y=0, z=0, p=0, l=0, t=0): s.pb['c_cog'].location = BL((x, y, z)); s.rot('c_cog', (p, l, t))
    def root(s, x=0, y=0, z=0, t=0): s.pb['c_root'].location = BL((x, y, z)); s.rot('c_root', (0, 0, t))
    def r3(s, bone, a): s.rot(bone, a)
    def clav(s, side, up=0, fwd=0): sg = 1 if side == 'l' else -1; s.rot('c_clavicle_' + side, (0, -sg * up, -sg * fwd))
    # ---- hands ---------------------------------------------------------------------------
    def hand_matrix(s, side, pos, point, palm):
        """armature space matrix of the hand bone: wrist position, finger direction, palm normal (bone Z = thumb side)"""
        y = DB(point); n = DB(palm); n = (n - y * n.dot(y)).normalized(); z = n.cross(y) if side == 'l' else y.cross(n); x = y.cross(z)
        M = Matrix((x, y, z)).transposed().to_4x4(); M.translation = BL(pos); return M
    def space_bone(s, side, sp): return {'root': 'c_root', 'chest': 'c_spine_04', 'cog': 'c_cog', 'head': 'o_head', 'emitter': 'c_emitter_r', 'hand_r': 'o_hand_r'}[sp]
    def rel(s, M, sp):
        """interpret M as given in the REST frame of a space bone and carry it along with that bone's current pose"""
        if sp == 'root' or sp is None: b = 'c_root'
        else: b = s.space_bone('l', sp)
        return s.pb[b].matrix @ s.bones[b].matrix_local.inverted() @ M
    def ik_hand(s, side, M, elbow=None):
        """solve the arm with the rig's own IK so that the hand bone reaches M (armature space)"""
        s.setp('arm_ik_' + side, 1.0); s.setp('hand_space_' + side, 0); s.upd()
        if elbow is not None:
            sh = s.pb['o_upperarm_' + side].head; mid = .5 * (sh + M.translation); s.pb['c_elbow_pole_' + side].matrix = Matrix.Translation(mid + DB(elbow) * .6); s.upd()
        s.pb['c_hand_ik_' + side].matrix = M; s.upd()
    def snap_fk(s, side):
        """match the FK arm to the evaluated result, return local quaternions"""
        out = {}
        for b in ('upperarm', 'lowerarm', 'hand'):
            R = s.pb[f'o_{b}_{side}'].matrix.to_quaternion(); c = s.pb[f'c_{b}_fk_{side}']; par = s.pb['o_clavicle_' + side] if b == 'upperarm' else s.pb[f'o_{"upperarm" if b == "lowerarm" else "lowerarm"}_{side}']
            rest = (s.bones[par.name].matrix_local.to_quaternion().inverted() @ s.bones[c.name].matrix_local.to_quaternion()); q = (par.matrix.to_quaternion() @ rest).inverted() @ R; out[b] = q.normalized()
        for b, q in out.items(): s.pb[f'c_{b}_fk_{side}'].rotation_quaternion = q
        return out
    def hand(s, side, pos, point, palm, elbow=None, sp='root', fk=False):
        M = s.rel(s.hand_matrix(side, pos, point, palm), sp); s.ik_hand(side, M, elbow)
        if fk: s.snap_fk(side); s.setp('arm_ik_' + side, 0.0); s.upd()
    def fingers(s, side, v, **over):
        t = list(FINGERS[v] if isinstance(v, str) else v); b = 'c_fingers_' + side
        for f, x in zip(FN, t): s.setp('curl_' + f, over.get(f, x), b)
        s.setp('spread', over.get('spread', t[5]), b); s.setp('thumb_opp', over.get('thumb_opp', t[6]), b)
    # ---- feet ----------------------------------------------------------------------------
    def foot(s, side, x=0, y=0, z=0, yaw=0, roll=0, toe=0, heel_tw=0, ball_tw=0, bank=0, ankle=0, pitch=0, lean=0, knee=None):
        """x,y,z offset of the planted foot from its rest position"""
        c = 'c_foot_ik_' + side; s.pb[c].location = BL((x, y, z)); s.rot(c, (pitch, lean, yaw)); 
        for k, v in dict(roll=roll, toe_tip=toe, heel_twist=heel_tw, ball_twist=ball_tw, bank=bank, ankle_pitch=ankle).items(): s.setp(k, v, c)
        s.pb['c_knee_pole_' + side].location = BL(knee) if knee is not None else (0, 0, 0)

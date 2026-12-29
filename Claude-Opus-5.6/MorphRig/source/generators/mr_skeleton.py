"""MORPHRIG - single source of truth for proportions, joints and the export skeleton.

Sculpt space: centimetres, x = character left, y = forward, z = up, origin on the ground between the feet.
Blender space (metres): (x, -y, z) / 100  -> the character faces -Y, +X is the character's left.
"""
import numpy as np

HEIGHT = 180.0
HEAD_ORIGIN = np.array([0.0, 8.0, 166.3])          # eye line centre in body space

def bl(p):
    """sculpt cm -> blender metres"""
    p = np.asarray(p, float)
    return p * np.array([1.0, -1.0, 1.0]) * 0.01

def unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)

H = lambda x, y, z: HEAD_ORIGIN + np.array([x, y, z], float)

# ------------------------------------------------------------------ joints (left side, x>0)
ARM_DOWN = 42.0
_a = np.radians(ARM_DOWN)
SHOULDER = np.array([17.0, -2.0, 144.6])
UARM_DIR = unit([np.cos(_a), -0.03, -np.sin(_a)]); UARM_LEN = 28.0
ELBOW = SHOULDER + UARM_DIR * UARM_LEN
FARM_DIR = unit([np.cos(_a) * 0.985, 0.17, -np.sin(_a)]); FARM_LEN = 24.8
WRIST = ELBOW + FARM_DIR * FARM_LEN
# hand frame: X along the hand, Y towards the thumb (forward), Z back of the hand
HAND_X = unit([np.cos(_a) * 0.99, 0.12, -np.sin(_a)])
HAND_Y = unit(np.array([0.0, 1.0, 0.0]) - HAND_X * HAND_X[1])
HAND_Z = np.cross(HAND_X, HAND_Y); HAND_Z = HAND_Z if HAND_Z[2] > 0 else -HAND_Z
HAND_S = 1.04
def hand_pt(a, t, d):
    """along, thumbward, dorsal (cm)"""
    return WRIST + HAND_S * (HAND_X * a + HAND_Y * t + HAND_Z * d)

FINGERS = {                       # base (along, thumbward, dorsal), spread deg (+ = towards thumb), lengths, radii (base, pip, dip, tip)
    'index':  dict(base=(8.75, 2.65, .22), spread=5.0, len=(4.1, 2.45, 2.05), r=(1.00, .90, .82, .66), curl=(12, 14, 8)),
    'middle': dict(base=(9.10, .55, .42), spread=1.0, len=(4.6, 2.85, 2.15), r=(1.03, .92, .84, .68), curl=(13, 15, 9)),
    'ring':   dict(base=(8.60, -1.50, .25), spread=-4.5, len=(4.25, 2.65, 2.10), r=(.98, .87, .80, .65), curl=(15, 17, 10)),
    'pinky':  dict(base=(7.70, -3.35, -.10), spread=-11.0, len=(3.35, 1.95, 1.85), r=(.86, .77, .70, .57), curl=(17, 18, 11)),
}
THUMB = dict(pts=[(1.9, 2.0, -.75), (5.05, 4.55, -1.75), (8.05, 6.55, -2.15), (10.55, 7.75, -2.25)], r=(1.45, 1.18, 1.06, .82))

def finger_points(name):
    """joint chain (4 points) of a finger in sculpt space"""
    if name == 'thumb':
        return np.array([hand_pt(*p) for p in THUMB['pts']])
    f = FINGERS[name]; p = np.array(f['base'], float); out = [p.copy()]
    s = np.radians(f['spread']); ang = 0.0
    for L, c in zip(f['len'], f['curl']):
        ang += np.radians(c)
        d = np.array([np.cos(ang) * np.cos(s), np.cos(ang) * np.sin(s), -np.sin(ang)])
        p = p + d * L; out.append(p.copy())
    return np.array([hand_pt(*q) for q in out])

HIP = np.array([9.0, 0.2, 93.5]); KNEE = np.array([9.72, 1.3, 51.0]); ANKLE = np.array([9.9, -1.6, 10.2])
BALL = np.array([11.1, 11.6, 3.6]); TOE = np.array([11.8, 19.6, 3.0])
FOOT_YAW = 5.5

# ------------------------------------------------------------------ export skeleton
# name: (parent, head, tail, hint) ; hint = direction (sculpt space) the bone's local +Z axis should lean to
FWD = (0, 1, 0); UP = (0, 0, 1)

def build_bones():
    B = {}
    def add(n, p, h, t, z=FWD): B[n] = dict(parent=p, head=np.array(h, float), tail=np.array(t, float), z=np.array(z, float))
    add('root', None, (0, 0, 0), (0, -12, 0), UP)          # world aligned: identity rotation after import
    add('pelvis', 'root', (0, -.3, 97.0), (0, -.6, 104.0))
    add('spine_01', 'pelvis', (0, -.6, 104.0), (0, -.4, 113.0))
    add('spine_02', 'spine_01', (0, -.4, 113.0), (0, -1.0, 122.5))
    add('spine_03', 'spine_02', (0, -1.0, 122.5), (0, -2.2, 133.0))
    add('spine_04', 'spine_03', (0, -2.2, 133.0), (0, -3.6, 147.5))
    add('neck_01', 'spine_04', (0, -3.6, 147.5), (0, -2.4, 154.0))
    add('neck_02', 'neck_01', (0, -2.4, 154.0), (0, -.9, 160.0))
    add('head', 'neck_02', (0, -.9, 160.0), (0, -.3, 178.0))
    add('jaw', 'head', H(0, -6.6, -2.6), H(0, .6, -10.4), UP)
    tg = [H(0, -4.6, -8.0), H(0, -2.6, -7.35), H(0, -1.0, -7.25), H(0, .55, -7.3)]
    add('tongue_01', 'jaw', tg[0], tg[1], UP); add('tongue_02', 'tongue_01', tg[1], tg[2], UP); add('tongue_03', 'tongue_02', tg[2], tg[3], UP)
    # hair lock (character right side) and hip strap: filled in from the hair / strap generators
    hl = HAIR_CHAIN
    for i in range(3): add(f'hair_0{i+1}', 'head' if i == 0 else f'hair_0{i}', hl[i], hl[i + 1], FWD)
    sc = STRAP_CHAIN
    for i in range(3): add(f'strap_0{i+1}', 'pelvis' if i == 0 else f'strap_0{i}', sc[i], sc[i + 1], FWD)
    add('beacon', 'pelvis', BEACON_DOCK, BEACON_DOCK + unit(BEACON_UP) * 6.0, UP)
    for s, sg in (('_l', 1), ('_r', -1)):
        m = lambda p: np.asarray(p, float) * np.array([sg, 1, 1])
        add('eye' + s, 'head', m(H(3.32, -.72, 0)), m(H(3.32, 1.6, 0)), UP)
        add('clavicle' + s, 'spine_04', m((1.8, 1.6, 145.8)), m(SHOULDER), UP)
        add('upperarm' + s, 'clavicle' + s, m(SHOULDER), m(ELBOW), FWD)
        add('upperarm_twist_01' + s, 'upperarm' + s, m(SHOULDER + UARM_DIR * UARM_LEN * .02), m(SHOULDER + UARM_DIR * UARM_LEN * .45), FWD)
        add('upperarm_twist_02' + s, 'upperarm' + s, m(SHOULDER + UARM_DIR * UARM_LEN * .5), m(SHOULDER + UARM_DIR * UARM_LEN * .95), FWD)
        add('lowerarm' + s, 'upperarm' + s, m(ELBOW), m(WRIST), FWD)
        add('lowerarm_twist_01' + s, 'lowerarm' + s, m(ELBOW + FARM_DIR * FARM_LEN * .40), m(ELBOW + FARM_DIR * FARM_LEN * .68), FWD)
        add('lowerarm_twist_02' + s, 'lowerarm' + s, m(ELBOW + FARM_DIR * FARM_LEN * .72), m(ELBOW + FARM_DIR * FARM_LEN * .99), FWD)
        add('hand' + s, 'lowerarm' + s, m(WRIST), m(hand_pt(8.6, .2, .1)), m(HAND_Y))
        add('shoulder_corr' + s, 'clavicle' + s, m(SHOULDER + np.array([1.0, 0, 3.6])), m(SHOULDER + np.array([5.0, 0, 5.0])), FWD)
        add('elbow_corr' + s, 'upperarm' + s, m(ELBOW + np.array([0, -2.4, 0])), m(ELBOW + np.array([0, -6.0, 0])), UP)
        for f in ('thumb', 'index', 'middle', 'ring', 'pinky'):
            q = finger_points(f)
            for i in range(3):
                add(f'{f}_0{i+1}{s}', 'hand' + s if i == 0 else f'{f}_0{i}{s}', m(q[i]), m(q[i + 1]), m(HAND_Z))
        add('thigh' + s, 'pelvis', m(HIP), m(KNEE), FWD)
        add('thigh_twist_01' + s, 'thigh' + s, m(HIP + (KNEE - HIP) * .04), m(HIP + (KNEE - HIP) * .48), FWD)
        add('calf' + s, 'thigh' + s, m(KNEE), m(ANKLE), FWD)
        add('calf_twist_01' + s, 'calf' + s, m(KNEE + (ANKLE - KNEE) * .5), m(KNEE + (ANKLE - KNEE) * .95), FWD)
        add('foot' + s, 'calf' + s, m(ANKLE), m(BALL), UP)
        add('ball' + s, 'foot' + s, m(BALL), m(TOE), UP)
        add('hip_corr' + s, 'pelvis', m((9.6, -8.5, 91.0)), m((9.8, -14.0, 90.0)), UP)
        add('knee_corr' + s, 'thigh' + s, m(KNEE + np.array([0, 4.6, 0])), m(KNEE + np.array([0, 9.0, 0])), UP)
    add('pauldron_r', 'clavicle_r', (-19.0, -2.0, 149.5), (-26.0, -2.0, 146.0), FWD)
    m = lambda p: np.asarray(p, float) * np.array([-1, 1, 1])
    e0 = ELBOW + FARM_DIR * FARM_LEN * .60 + HAND_Z * 4.2
    add('emitter_r', 'lowerarm_twist_02_r', m(e0), m(e0 + FARM_DIR * 9.0), m(HAND_Z))
    c0 = ELBOW + FARM_DIR * FARM_LEN * .60 + HAND_Z * 5.4
    add('cell', 'emitter_r', m(c0), m(c0 - FARM_DIR * 5.6), m(HAND_Z))
    b0 = ELBOW + FARM_DIR * FARM_LEN * .16 - HAND_Y * 4.9 + HAND_Z * .6
    add('blade_01_r', 'lowerarm_r', m(b0), m(b0 + FARM_DIR * 20.0), m(HAND_Z))
    add('blade_02_r', 'blade_01_r', m(b0 + FARM_DIR * 1.0), m(b0 + FARM_DIR * 21.0), m(HAND_Z))
    return B

HAIR_CHAIN = np.array([H(-5.2, 1.2, 7.4), H(-7.4, 2.4, 3.6), H(-7.9, 2.3, -.8), H(-7.0, 1.9, -5.4)])
STRAP_CHAIN = np.array([(-12.6, -11.6, 100.0), (-14.6, -13.6, 92.5), (-15.0, -14.2, 85.0), (-15.1, -14.2, 77.5)], float)
BEACON_DOCK = np.array([7.36, -16.24, 95.2]); BEACON_UP = np.array([.42, -.90, .06])   # refined by mr_hard.BEACON_F

BONES = build_bones()
ORDER = list(BONES)

if __name__ == '__main__':
    print(len(BONES), 'bones'); print('elbow', ELBOW.round(1), 'wrist', WRIST.round(1), 'tip', finger_points('middle')[-1].round(1))
    print('hand axes', HAND_X.round(3), HAND_Y.round(3), HAND_Z.round(3))

"""MORPHRIG - named attachment points: bone + rest-pose position (cm, sculpt space) + axis directions (X forward, Z up)."""
import numpy as np
import mr_skeleton as SK, mr_hard as HD
m3 = np.array([-1.0, 1, 1])

def table():
    U = SK.unit; F = HD.FE; Fo = lambda p: F(p) * m3; ex, ez = F.R[:, 0] * m3, F.R[:, 2] * m3; B = HD.FB; bx, bz = B.R[:, 0] * m3, B.R[:, 2] * m3; gl = SK.hand_pt(8.2, .8, -2.6); T = {}
    def add(n, bone, p, x, z, note): T[n] = dict(bone=bone, pos=np.asarray(p, float), x=U(x), z=U(np.asarray(z, float) - U(x) * (np.asarray(z, float) @ U(x))), note=note)
    add('hand_l', 'hand_l', gl, SK.HAND_X, SK.HAND_Z, 'left palm grip centre'); add('hand_r', 'hand_r', gl * m3, SK.HAND_X * m3, SK.HAND_Z * m3, 'right (cyber) palm grip centre')
    add('emitter_muzzle', 'emitter_r', Fo((9.4, 0, 1.0)), ex, ez, 'projectile / beam origin, X = shooting direction'); add('emitter_cell', 'emitter_r', Fo(HD.CELL_C), ex, ez, 'seated power cell'); add('cell_core', 'cell', Fo(HD.CELL_C), ex, ez, 'power cell glow')
    add('blade_base', 'blade_01_r', B((1.0, 0, 0)) * m3, bx, bz, 'start of the cutting edge when extended'); add('blade_tip', 'blade_02_r', B((20.2, 0, -1.0)) * m3, bx, bz, 'blade tip (trace end)')
    add('beacon', 'beacon', HD.BEACON_F.o, HD.BEACON_F.R[:, 0], HD.BEACON_F.R[:, 2], 'beacon body, Z = its own up axis'); add('beacon_dock', 'pelvis', HD.BEACON_F.o, HD.BEACON_F.R[:, 0], HD.BEACON_F.R[:, 2], 'belt dock'); add('cell_pouch', 'pelvis', HD.CELL_POUCH.o, HD.CELL_POUCH.R[:, 0], HD.CELL_POUCH.R[:, 2], 'spare cells')
    add('chest_core', 'spine_04', (0, 14, 131), (0, 1, 0), (0, 0, 1), 'self cast centre'); add('back_unit', 'spine_04', (0, -19, 134), (0, -1, 0), (0, 0, 1), 'exhaust / status fx'); add('console', 'lowerarm_l', SK.ELBOW + SK.FARM_DIR * 14 + SK.HAND_Z * 9, SK.FARM_DIR, SK.HAND_Z, 'uplink hologram over the left forearm')
    add('head_top', 'head', (0, 6, 184), (0, 1, 0), (0, 0, 1), 'overhead status icon'); add('eye_view', 'head', SK.HEAD_ORIGIN + np.array([0, 2, 0]), (0, 1, 0), (0, 0, 1), 'face camera focus'); add('voice', 'jaw', SK.HEAD_ORIGIN + np.array([0, 3, -7]), (0, 1, 0), (0, 0, 1), 'dialogue audio')
    for s, k in (('l', 1), ('r', -1)): add('foot_' + s, 'foot_' + s, (k * SK.ANKLE[0], SK.ANKLE[1] + 4, 0), (0, 1, 0), (0, 0, 1), 'sole contact fx'); add('hit_' + s, 'clavicle_' + s, (k * 15, 0, 142), (k, 0, 0), (0, 0, 1), 'side impact fx')
    return T

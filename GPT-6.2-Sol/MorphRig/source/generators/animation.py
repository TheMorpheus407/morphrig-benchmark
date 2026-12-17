"""Procedural key poses and contact solving for the authored Operative motions.

Animator-facing actions retain sparse quaternion and translation keys. A distinct
copy is evaluated and sampled at 30 FPS for each export take.
"""
import math
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

from motion_catalog import SAMPLE_RATE, animation_entries, read_alignment, write_manifest
from speech import CLOSED_EYE

TAU = math.tau
RAD = math.radians
AXES = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
SIDES = ('L', 'R')
DIGITS = ('thumb', 'index', 'middle', 'ring', 'pinky')
DIRECTION_ANGLES = {'f': 0, 'fl': 45, 'l': 90, 'bl': 135, 'b': 180, 'br': -135, 'r': -90, 'fr': -45}


def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))


def ease(value):
    value = clamp(value)
    return value * value * (3.0 - 2.0 * value)


def mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


def wave(value):
    return math.sin(TAU * value)


def pulse(time, onset, peak, end):
    if time <= peak:
        return ease((time - onset) / (peak - onset))
    return 1.0 - ease((time - peak) / (end - peak))


def travel(direction):
    angle = RAD(DIRECTION_ANGLES[direction])
    return math.sin(angle), -math.cos(angle)


def euler(angles):
    return Euler(tuple(map(RAD, angles)), 'XYZ').to_quaternion()


def arm(x, y, z, pole_x, pole_y=.28, pole_z=-.72, pitch=0, roll=0, yaw=0, curl=.22, spread=.09):
    return (x, y, z, pole_x, pole_y, pole_z, pitch, roll, yaw, curl, spread)


def leg(x, y, z=.105, pitch=0, yaw=0, toe=0, pole_x=0, pole_y=-1, pole_z=0):
    return (x, y, z, pitch, yaw, toe, pole_x, pole_y, pole_z)


BASE = {
    'root': (0, 0, 0), 'hips': (0, 0, -.018, 0, 0, 0),
    'spine_01': (0, 0, 0), 'spine_02': (0, 0, 0), 'chest': (0, 0, 0),
    'neck': (0, 0, 0), 'head': (0, 0, 0), 'cable': (0, 0, 0, 0, 0, 0),
    'clavicle.L': (0, 0, 0), 'clavicle.R': (0, 0, 0),
    'leg.L': leg(.112, .01), 'leg.R': leg(-.112, .01),
    'arm.L': arm(.31, -.055, .965, 1), 'arm.R': arm(-.31, -.067, .973, -1),
    'cell': (0, 0, 0, 0), 'beacon': (0, .125, .104, .980),
    'aim': (0, 0, 0), 'jaw': (0, 0, 0),
    'extra': (0, 0, 0),
}


def pose(**channels):
    output = BASE.copy()
    for key, value in channels.items():
        output[key.replace('__', '.')] = value
    return output


def modify(source, **channels):
    output = source.copy()
    for key, value in channels.items():
        output[key.replace('__', '.')] = value
    return output


def blend(a, b, amount):
    return {name: mix(value, b[name], amount) for name, value in a.items()}


def sequence(time, *keys):
    """Piecewise eased timing preserves explicit anticipation and contact poses."""
    for (start, a), (end, b) in zip(keys, keys[1:]):
        if time <= end:
            return blend(a, b, ease((time - start) / (end - start)))
    return keys[-1][1]


NEUTRAL = pose()
GUARD = pose(
    hips=(.006, -.025, -.036, 8, -2, 4), spine_02=(-4, 0, -4),
    chest=(-2, 0, -5), head=(-3, 2, 4),
    leg__L=leg(.153, -.102, yaw=6), leg__R=leg(-.148, .101, yaw=-6),
    arm__L=arm(.292, -.206, 1.133, 1, curl=.36),
    arm__R=arm(-.287, -.219, 1.16, -1, curl=.45),
)
DIALOGUE = pose(
    hips=(-.009, .002, -.019, 1, 0, 1),
    leg__L=leg(.117, -.039, yaw=4), leg__R=leg(-.121, .056, yaw=-6),
    arm__L=arm(.303, -.086, 1.014, 1, curl=.19),
    arm__R=arm(-.316, -.082, 1.008, -1, curl=.24),
)
WOUNDED = modify(
    GUARD, hips=(-.042, -.023, -.092, 13, 6, -7), chest=(7, 3, 13),
    head=(-6, -6, 8), arm__L=arm(-.076, -.158, 1.071, 1, curl=.52),
    arm__R=arm(-.317, -.149, 1.032, -1, curl=.56),
)
STUN = pose(
    hips=(.019, .025, -.082, 10, -6, 2), chest=(10, 4, 3), head=(15, 9, -12),
    leg__L=leg(.166, -.059, yaw=14), leg__R=leg(-.144, .086, yaw=-12),
    arm__L=arm(.186, -.104, 1.350, 1, -.06, -.35, roll=-21, curl=.32),
    arm__R=arm(-.322, -.097, 1.124, -1, curl=.12), jaw=(6, 0, 0),
)
SLEEP = pose(
    hips=(-.012, .09, -.379, 18, 6, -13), spine_02=(11, 4, 3),
    chest=(7, 7, -9), head=(24, -9, 10),
    leg__L=leg(.174, -.134, yaw=17), leg__R=leg(-.143, -.06, yaw=-13),
    arm__L=arm(.131, -.194, .805, 1, curl=.38),
    arm__R=arm(-.118, -.169, .838, -1, curl=.42),
)
JUMP = pose(
    hips=(0, .018, -.051, -6, -5, 9), chest=(1, -4, -12), head=(-8, 4, 3),
    leg__L=leg(.124, -.227, .37, -19, 8, -10), leg__R=leg(-.158, .216, .243, -18, -7, -5),
    arm__L=arm(.341, -.25, 1.22, 1, curl=.31), arm__R=arm(-.412, .082, 1.109, -1, curl=.36),
)
FALL = pose(
    hips=(0, -.017, -.032, 12, 2, -6), chest=(-9, 3, 9), head=(11, -4, -9),
    leg__L=leg(.198, .07, .215, -31, 13), leg__R=leg(-.203, .167, .26, -35, -14),
    arm__L=arm(.508, -.103, 1.314, 1, -.42, -.04, curl=.11, spread=.45),
    arm__R=arm(-.479, -.028, 1.302, -1, -.49, -.03, curl=.15, spread=.41),
)
KNOCK_AIR = pose(
    hips=(-.014, .073, -.12, -27, -12, 13), spine_02=(-8, 9, -11), chest=(-8, -7, 2), head=(4, 12, -6),
    leg__L=leg(.223, -.091, .34, 16, 23), leg__R=leg(-.146, -.257, .238, 13, -17),
    arm__L=arm(.448, .128, 1.376, 1, -.3, -.05, curl=.13, spread=.46),
    arm__R=arm(-.391, .108, 1.533, -1, -.34, -.06, curl=.14, spread=.4),
    jaw=(11, 0, 0),
)
FRONT_FLOOR = pose(
    hips=(.01, .201, -.728, 84, -4, -7), chest=(4, 3, 3), head=(-13, -6, -18),
    leg__L=leg(.172, .939, .147, 58, 16, 7, 0, -.22, -.9),
    leg__R=leg(-.165, .973, .117, 38, -13, 10, -.2, -.21, -.86),
    arm__L=arm(.252, -.283, .104, 1, -.15, .15, -5, 12, 0, .14, .40),
    arm__R=arm(-.262, -.404, .109, -1, .03, .16, -9, -16, 9, .21, .26),
)
BACK_FLOOR = pose(
    hips=(-.027, -.16, -.715, -85, 0, 8), chest=(-6, -4, 1), head=(14, 10, 5),
    leg__L=leg(.161, -.872, .108, -13, 18, -7, .12, .0, 1),
    leg__R=leg(-.199, -.909, .112, -27, -18, -3, -.14, 0, 1),
    arm__L=arm(.368, .265, .118, 1, .1, .2, 12, 22, -5, .11, .32),
    arm__R=arm(-.217, .148, .196, -1, -.1, .32, 11, -10, 14, .44, .12),
)
DEAD_FRONT = modify(
    FRONT_FLOOR, hips=(-.014, .221, -.744, 87, -3, -8), head=(-5, -12, -26),
    arm__L=arm(.276, -.335, .101, 1, .12, .12, -5, 12, 5, .20, .28),
    arm__R=arm(-.304, -.345, .095, -1, .02, .11, -5, -15, 4, .24, .18),
)
DEAD_BACK = modify(
    BACK_FLOOR, hips=(-.029, -.168, -.739, -88, -4, 10), head=(6, 8, 20),
    leg__L=leg(.204, -.906, .099, -14, 21, -4, .12, 0, 1),
    arm__L=arm(.332, .302, .093, 1, .12, .13, 9, 11, 7, .17, .29),
    arm__R=arm(-.352, .236, .09, -1, -.12, .15, 9, -18, 19, .32, .24),
)
CROUCH = pose(
    hips=(-.008, .067, -.247, 27, -3, 3), spine_02=(5, 1, 0), chest=(-8, 0, -3),
    head=(-17, 0, 2), leg__L=leg(.169, -.101, yaw=12), leg__R=leg(-.165, .015, yaw=-14),
    arm__L=arm(.23, -.267, .90, 1, curl=.13, spread=.30),
    arm__R=arm(-.241, -.259, .912, -1, curl=.23, spread=.28),
)
CHANNEL = modify(
    GUARD, hips=(-.018, -.032, -.052, 9, 2, 8), chest=(2, 0, -12),
    arm__R=arm(-.185, -.454, 1.343, -1, .14, -.65, yaw=8, curl=.56),
    arm__L=arm(-.027, -.30, 1.228, 1, .1, -.58, pitch=3, roll=20, curl=.45),
    head=(-4, 0, 1),
)
CHARGE = modify(
    GUARD, hips=(-.032, .023, -.107, 7, 3, -12), chest=(7, -7, 12), head=(0, 6, -10),
    arm__L=arm(.039, -.235, 1.174, 1, .00, -.68, roll=18, curl=.44, spread=.6),
    arm__R=arm(-.211, -.205, 1.079, -1, .17, -.78, roll=-23, curl=.51, spread=.5),
)
UPLINK = modify(
    NEUTRAL, hips=(.014, -.018, -.027, 4, -2, -4), spine_02=(2, 0, 3), head=(18, 2, -15),
    arm__R=arm(-.178, -.304, 1.257, -1, .03, -.71, roll=-25, curl=.36),
    arm__L=arm(-.054, -.332, 1.282, 1, .02, -.67, roll=33, curl=.25, spread=.25),
)


def idle(clip, time):
    main = {'idle_relaxed': NEUTRAL, 'idle_combat': GUARD, 'idle_wounded': WOUNDED}[clip]
    breath, shift = wave(time), wave(time + .25)
    hips = main['hips']
    return modify(
        main, hips=(hips[0] + .011 * breath, hips[1] + .004 * shift,
                    hips[2] + .008 * breath, hips[3] + breath, hips[4] - .85 * shift, hips[5]),
        chest=mix(main['chest'], tuple(a + b for a, b in zip(main['chest'], (2.1, -.75, 1.6))), breath),
        head=tuple(a + b for a, b in zip(main['head'], (-1.7 * breath, 1.1 * shift, 4 * shift))),
    )


def boot_roll_height(pitch_degrees, toe_degrees):
    # Outsole pivot geometry matches the generated boot: heel y=.077, ball
    # y=-.113 and tip y=-.191. Keep the lowest articulated sole endpoint on z=0.
    angle, toe = map(RAD, (pitch_degrees, toe_degrees))
    sine, cosine = math.sin(angle), math.cos(angle)
    heel_height = .067 * sine - .105 * cosine
    ball_height = -.123 * sine - .105 * cosine
    toe_y = -.123 - .078 * math.cos(toe) + .037 * math.sin(toe)
    toe_z = -.068 - .078 * math.sin(toe) - .037 * math.cos(toe)
    toe_height = toe_y * sine + toe_z * cosine
    return -min(heel_height, ball_height, toe_height)


def gait(clip, time):
    mode, direction = clip.split('_')
    sprint = mode == 'sprint'
    walk = mode == 'walk'
    duty = .6 if walk else .30 if sprint else .36
    duration = 1.0 if walk else .60 if sprint else 22 / 30
    speed = 1.50 if walk else 6.50 if sprint else 4.00
    dx, dy = travel(direction)
    stride = speed * duration
    breath = wave(time * 2 - .22)
    dip = .024 if walk else .098 if sprint else .082
    hips = (.035 * wave(time + .25) + dx * .029, -.045 if sprint else 0,
            -dip + (.011 if walk else .057) * breath, -dy * (7 if walk else 26 if sprint else 16),
            dx * (5 if walk else 9) + 4 * wave(time), 7.0 * wave(time))
    out = pose(
        hips=hips, spine_01=(3, -dx * 2.1, 2 * wave(time)),
        chest=(-2, dx * -3.9, -11 * wave(time)),
        head=(-hips[3] * .45, -hips[4] * .6, 4 * wave(time)),
    )
    for side, sign, offset in (('L', 1, 0), ('R', -1, .5)):
        phase = (time + offset) % 1
        if phase < duty:
            progress = phase / duty
            motion = stride * duty * (.5 - progress)
            lift = 0
            pitch = -10 * (1 - ease(progress / .25)) + 16 * ease((progress - .63) / .37)
            toe = -12 * ease((progress - .65) / .35)
        else:
            progress = (phase - duty) / (1 - duty)
            motion = stride * duty * (ease(progress) - .5)
            lift = (math.sin(math.pi * progress) ** 1.3) * (.127 if walk else .249 if sprint else .211)
            pitch = -10 + (22 if walk else 38) * math.sin(math.pi * progress)
            toe = -5 * math.sin(math.pi * progress)
        wide = (.124 if walk else .139) + .046 * abs(dx)
        bend = 0.04 * sign + dx * (0.18 if abs(dx) > .5 else .07)
        foot_yaw = sign * 7 + dx * 15 * (1 if dy < .25 else -1)
        crossover_clearance = .105 * (dx ** 2) * sign
        height = boot_roll_height(pitch, toe) + lift
        out[f'leg.{side}'] = leg(sign * wide + dx * motion, dy * motion + .011 + crossover_clearance,
                                  height, pitch, foot_yaw, toe, bend)
        swing = wave(phase - .25)
        arm_depth = .111 if walk else .253 if sprint else .194
        wrist = arm(sign * (.325 + abs(dx) * .035) - dx * swing * .055,
                    -.061 - dy * swing * arm_depth,
                    (.982 if walk else 1.111 + (.029 if sprint else 0)) - (.042 if walk else .125) * swing,
                    sign * (1.0 if walk else .75), .24, -.70, roll=sign * 7,
                    curl=.23 if walk else .55, spread=.09)
        out[f'arm.{side}'] = wrist
    return out


def turn(clip, time):
    sign = 1 if ('_l' in clip) else -1
    pivot = clip.startswith('pivot_')
    total_yaw = sign * (180 if pivot else 90)
    yaw = total_yaw * ease((time - .14) / .72)
    lead = 1 if sign > 0 else -1
    hips = (.025 * sign * math.sin(math.pi * time), 0, -.042 - (.044 if pivot else .027) * math.sin(math.pi * time),
            12 * math.sin(math.pi * time) if pivot else 3, -sign * 7 * math.sin(math.pi * time), yaw)
    out = modify(GUARD, hips=hips, chest=(1, 0, sign * 15 * math.sin(math.pi * time)),
                 head=(-2, -2, sign * 23 * math.sin(math.pi * time)))
    for side, side_sign in (('L', 1), ('R', -1)):
        first = side_sign == -lead
        start, end = (.18, .49) if first else (.53, .87)
        step = clamp((time - start) / (end - start))
        angle = RAD(total_yaw * ease(step))
        radius = .135 * side_sign
        lift = (.115 if pivot else .084) * math.sin(math.pi * step)
        out[f'leg.{side}'] = leg(radius * math.cos(angle), radius * math.sin(angle),
                                  .105 + lift, yaw=total_yaw * ease(step) + side_sign * 6,
                                  pole_x=math.sin(RAD(yaw)), pole_y=-math.cos(RAD(yaw)))
        wrist = out[f'arm.{side}']
        angle = RAD(yaw)
        out[f'arm.{side}'] = (
            wrist[0] * math.cos(angle) - wrist[1] * math.sin(angle),
            wrist[0] * math.sin(angle) + wrist[1] * math.cos(angle), wrist[2],
            side_sign * math.cos(angle), side_sign * math.sin(angle), -.70, *wrist[6:],
        )
    return out


def dash(clip, time):
    dx, dy = travel(clip[-1])
    ux, uy = -dy, dx

    def stance(lunge, dip, forward_leg, behind_leg, rise):
        return modify(
            GUARD, hips=(dx * lunge, dy * lunge, dip, -dy * 29, dx * 27, dx * 9),
            chest=(dy * 10, -dx * 8, -dx * 15), head=(dy * 11, -dx * 12, dx * 4),
            leg__L=leg(.128 * ux + forward_leg * dx, .128 * uy + forward_leg * dy, .105 + rise,
                       11, dx * 14, -11, dx * .45, -1, 0),
            leg__R=leg(-.139 * ux + behind_leg * dx, -.139 * uy + behind_leg * dy, .12 + rise * .46,
                       16, -dx * 12, -10, dx * .3, -1, 0),
            arm__L=arm(.295 - dx * .18, -.123 - dy * .17, 1.20, 1, curl=.41),
            arm__R=arm(-.318 + dx * .14, -.13 + dy * .09, 1.01, -1, curl=.53),
        )

    # Integrate an accelerating coast and a braking tail, normalized to exactly two meters.
    t = clamp(time)
    if t < .15:
        distance = 0.5 * t * t / .15
    elif t < .74:
        distance = .075 + t - .15
    else:
        elapsed = t - .74
        distance = .665 + elapsed - elapsed * elapsed / (.52)
    distance *= 2.0 / .795
    out = sequence(time, (0, GUARD), (.12, stance(-.070, -.104, .12, -.25, 0)),
                   (.33, stance(.11, -.13, .35, -.28, .10)),
                   (.66, stance(.12, -.12, .24, -.26, .06)),
                   (.85, stance(.043, -.118, .32, -.24, 0)), (1, GUARD))
    return modify(out, root=(distance * dx, distance * dy, 0))


def actions_travel(clip, time):
    if clip.startswith(('walk_', 'run_', 'sprint_')):
        return gait(clip, time)
    if clip.startswith(('turn_', 'pivot_')):
        return turn(clip, time)
    if clip.startswith('dash_'):
        return dash(clip, time)
    if clip == 'start_f':
        first = gait('walk_f', 0)
        ready = modify(GUARD, hips=(.018, .032, -.062, 12, -4, 5),
                       leg__L=leg(.117, -.021), leg__R=leg(-.113, .041),
                       arm__R=arm(-.291, .061, 1.009, -1))
        return sequence(time, (0, NEUTRAL), (.28, ready), (.63, gait('walk_f', .83)), (1, first))
    if clip == 'stop_f':
        brace = modify(CROUCH, hips=(.014, .066, -.12, -7, -6, 9),
                       leg__L=leg(.119, -.318, yaw=7), leg__R=leg(-.127, -.055, yaw=-8),
                       arm__L=arm(.267, -.301, 1.147, 1), arm__R=arm(-.363, -.131, 1.132, -1))
        gather = modify(NEUTRAL, leg__R=leg(-.13, -.075, .16, -8, -8), hips=(.032, -.071, -.06, 6, 4, -4))
        return sequence(time, (0, gait('walk_f', .75)), (.34, brace), (.72, gather), (1, NEUTRAL))
    if clip == 'jump_start':
        takeoff = modify(JUMP, hips=(0, -.055, .019, -3, -7, 9),
                         leg__L=leg(.129, -.156, .18, 16), leg__R=leg(-.12, .094, .12, 22, -5, 14),
                         arm__R=arm(-.387, -.113, 1.294, -1), arm__L=arm(.298, -.298, 1.422, 1))
        return sequence(time, (0, GUARD), (.31, CROUCH), (.74, takeoff), (1, JUMP))
    if clip in ('jump_air', 'fall'):
        main = JUMP if clip == 'jump_air' else FALL
        swing = wave(time)
        return modify(main, hips=tuple(a + b for a, b in zip(main['hips'], (.02 * swing, 0, .019 * swing, 4 * swing, 3 * swing, 3 * swing))),
                      leg__L=mix(main['leg.L'], FALL['leg.L'], .28 * (1 - math.cos(TAU * time))),
                      leg__R=tuple(a + b for a, b in zip(main['leg.R'], (0, .044 * swing, .041 * swing, -7 * swing, 0, 0, 0, 0, 0))))
    if clip in ('jump_land', 'land_heavy'):
        heavy = clip == 'land_heavy'
        catch = modify(GUARD, hips=(0, -.035, -.048, 9, -3, 3), leg__L=leg(.15, -.132, yaw=12),
                       leg__R=leg(-.161, .074, .135, 3, -9), arm__L=arm(.376, -.189, 1.137, 1),
                       arm__R=arm(-.412, -.108, 1.228, -1))
        depth = modify(CROUCH, hips=(-.027, .019, -.43 if heavy else -.205, 30 if heavy else 18, 6, 1),
                       leg__L=leg(.15, -.132, yaw=12), leg__R=leg(-.161, .074, yaw=-9),
                       arm__L=arm(.191, -.417 if heavy else -.326, .20 if heavy else .794, 1),
                       arm__R=arm(-.243, -.278, .71 if heavy else .83, -1))
        return sequence(time, (0, catch), (.29, depth), (.62, blend(depth, GUARD, .47)), (1, GUARD))
    if clip == 'blink_out':
        coil = modify(GUARD, hips=(.029, -.04, -.109, 19, -12, 17), chest=(11, -7, -18),
                      arm__L=arm(.085, -.22, 1.165, 1, curl=.55), arm__R=arm(-.09, -.279, 1.37, -1, curl=.69))
        return sequence(time, (0, GUARD), (.7, coil), (1, blend(coil, CROUCH, .46)))
    if clip == 'blink_in':
        arrive = modify(CROUCH, hips=(.03, -.041, -.254, 23, -9, 16),
                        arm__L=arm(.353, -.302, .973, 1), arm__R=arm(-.229, -.285, 1.243, -1),
                        leg__L=leg(.162, -.129, .132, 4), leg__R=leg(-.179, .117, .159, 17))
        return sequence(time, (0, arrive), (.35, CROUCH), (.62, blend(CROUCH, GUARD, .66)), (1, GUARD))
    raise KeyError(clip)

MELEE_KEYS = {
    'melee_1': (
        (0.29, (-.394, .076, 1.565), (8, -8, -31), (-.024, .027, -.074, 7, -7, -22)),
        (.47, (-.136, -.458, 1.331), (16, 7, 19), (.02, -.054, -.072, 15, 9, 20)),
        (.64, (.151, -.227, 1.029), (19, 7, 33), (.047, -.067, -.115, 21, 9, 25)),
    ),
    'melee_2': (
        (.26, (.094, -.254, 1.09), (12, 8, 32), (.037, -.012, -.104, 12, 8, 26)),
        (.45, (-.153, -.467, 1.356), (4, -4, -7), (-.016, -.057, -.083, 8, -9, -7)),
        (.65, (-.534, -.155, 1.477), (-7, -8, -31), (-.06, -.031, -.075, 2, -11, -24)),
    ),
    'melee_3': (
        (.34, (-.228, .036, 1.758), (-15, -12, -27), (-.025, .046, -.111, -12, -8, -19)),
        (.53, (-.198, -.502, 1.158), (28, 4, 1), (.002, -.081, -.151, 23, 4, 5)),
        (.72, (-.073, -.426, .827), (25, 9, 20), (.056, -.113, -.204, 28, 8, 17)),
    ),
}


def slash(clip, time):
    stages = [(0, GUARD)]
    for point, wrist, chest, hips in MELEE_KEYS[clip]:
        stages.append((point, modify(
            GUARD, hips=hips, spine_02=(8 * point, chest[1] * .34, chest[2] * .3), chest=chest,
            head=(-chest[0] * .48, chest[1] * -.4, chest[2] * -.26),
            arm__R=arm(*wrist, -1, .3, -.48, roll=25 - point * 62, curl=.73, spread=.04),
            arm__L=arm(.35 + point * .11, -.20 + point * .39, 1.16 + .17 * point,
                       1, .42, -.60, roll=-12, curl=.30, spread=.20),
            leg__L=leg(.172, -.168, yaw=10), leg__R=leg(-.171, .122, yaw=-16),
        )))
    return sequence(time, *stages, (1, GUARD))


def aimed(yaw, pitch, amount=1, grip=.55):
    return modify(
        GUARD, aim=(yaw, pitch, amount), hips=(.0, -.022, -.033, 5, 0, 0),
        spine_02=(0, 0, yaw * .115 * amount), chest=(-pitch * .16 * amount, -3, yaw * .29 * amount),
        neck=(-pitch * .33 * amount, 0, yaw * .15 * amount),
        head=(-pitch * .29 * amount, 1, yaw * .18 * amount),
        arm__R=arm(-.24, -.29, 1.277, -1, .20, -.84, curl=grip),
        arm__L=arm(.15, -.28, 1.182, 1, .24, -.87, curl=.36),
    )


def reload_action(time):
    held = modify(
        GUARD, hips=(.012, -.007, -.059, 8, -2, 3), chest=(5, -2, 10),
        head=(28, -3, -12), arm__R=arm(-.244, -.269, 1.231, -1, .22, -.79, -13, -15, 15, .58, .05),
        arm__L=arm(.029, -.277, 1.125, 1, -.16, -.85, 12, 65, -24, .25, .16),
    )
    grab = modify(held, cell=(1, 0, 0, 0), arm__L=arm(.0, -.3, 1.17, 1, -.05, -.86, 0, 10, -12, .71, .08))
    removed = modify(grab, cell=(1, .116, -.096, .021), head=(21, 7, 3),
                     arm__R=arm(-.279, -.208, 1.193, -1, .34, -.80, roll=-23, curl=.54))
    examine = modify(removed, cell=(1, .206, -.127, .068), head=(16, 7, 12),
                     arm__R=arm(-.267, -.195, 1.204, -1, .34, -.80, roll=-23, curl=.55))
    latched = modify(held, cell=(.7, 0, 0, 0), arm__L=arm(.0, -.3, 1.17, 1, -.05, -.86, 0, 10, -12, .61, .09))
    return sequence(time, (0, GUARD), (.2, held), (.32, grab), (.46, removed), (.57, examine),
                    (.74, grab), (.85, latched), (1, GUARD))


def deploy_action(time):
    fetch = modify(
        GUARD, hips=(.043, .010, -.064, 6, -5, 9), chest=(1, 5, 14), head=(19, 1, -17),
        arm__L=arm(.237, .044, .995, 1, .28, -.68, -9, -37, -18, .66, .05),
        arm__R=arm(-.311, -.201, 1.135, -1, curl=.33),
        beacon=(1, .125, .104, .980),
    )
    lift = modify(fetch, chest=(13, -5, -10), head=(14, 1, 7), beacon=(1, .194, -.207, 1.137),
                  arm__L=arm(.254, -.125, 1.181, 1, .12, -.86, -4, -20, -10, .63, .05))
    low = modify(
        CROUCH, hips=(.074, -.025, -.461, 36, -9, -9), spine_02=(11, 4, 3), chest=(-3, -1, 7),
        head=(5, -4, 1), leg__L=leg(.179, -.230, yaw=13), leg__R=leg(-.147, .173, .136, 27, -7),
        arm__L=arm(.233, -.488, .165, 1, -.14, .12, roll=28, curl=.6),
        arm__R=arm(-.202, -.166, .723, -1, curl=.32),
        beacon=(1, .184, -.52, .062),
    )
    clear = modify(low, beacon=(2, .184, -.52, .062),
                   arm__L=arm(.241, -.434, .24, 1, -.14, .12, roll=27, curl=.18, spread=.24))
    end = modify(GUARD, beacon=(2, .184, -.52, .062))
    return sequence(time, (0, GUARD), (.23, fetch), (.38, lift), (.60, low), (.67, clear), (1, end))


def action_combat(clip, time):
    if clip.startswith('melee_'):
        return slash(clip, time)
    if clip.startswith('aim_'):
        _, direction, side = clip.split('_')
        return aimed({'left': 60, 'center': 0, 'right': -60}[side],
                     {'down': -35, 'level': 0, 'up': 35}[direction])
    if clip in ('ranged_fire', 'ranged_burst'):
        if clip == 'ranged_fire':
            shot_times = (.28,)
        else:
            shot_times = (.20, .43, .66)
        pitch = sum(11 * pulse(time, fire - .025, fire + .065, fire + .22) for fire in shot_times)
        amount = ease(time / .17) * (1 - ease((time - .78) / .22))
        firing = aimed(0, pitch, amount)
        return modify(firing, head=(-pitch * .13, 1, 0), extra=(pitch, 0, 0))
    if clip == 'reload':
        return reload_action(time)
    if clip == 'deploy':
        return deploy_action(time)
    if clip == 'cast_directional':
        collect = modify(GUARD, chest=(-4, 1, 17), head=(0, 0, -11),
                         arm__L=arm(.195, -.165, 1.28, 1, .17, -.48, roll=25, curl=.5, spread=.40))
        release = modify(GUARD, chest=(8, 0, -15), head=(-5, 2, 10),
                         arm__L=arm(.131, -.511, 1.391, .70, .14, -.81, pitch=-11, roll=-19, curl=.04, spread=.48),
                         arm__R=arm(-.373, -.031, 1.215, -1, curl=.52))
        return sequence(time, (0, GUARD), (.24, collect), (.46, release), (.62, release), (1, GUARD))
    if clip == 'cast_ground':
        look = modify(GUARD, hips=(.023, -.029, -.077, 12, -5, 1), head=(30, 1, 8),
                      arm__L=arm(.317, -.147, 1.358, 1, roll=22, curl=.34, spread=.5))
        loose = modify(CROUCH, hips=(.039, -.085, -.224, 33, -4, -11), chest=(7, 4, 1), head=(14, 5, 10),
                       arm__L=arm(.17, -.495, .731, 1, .06, -.64, roll=19, curl=.05, spread=.46),
                       arm__R=arm(-.318, -.214, 1.085, -1, curl=.5))
        return sequence(time, (0, GUARD), (.32, look), (.63, loose), (.76, loose), (1, GUARD))
    if clip == 'cast_self':
        close = modify(GUARD, chest=(11, 0, 7), head=(17, 0, -6), jaw=(5, 0, 0),
                       arm__L=arm(-.067, -.203, 1.251, 1, -.02, -.56, roll=33, curl=.50),
                       arm__R=arm(.039, -.284, 1.24, -1, .03, -.63, roll=-28, curl=.53))
        open_ = modify(GUARD, hips=(0, .005, -.037, -9, 0, 1), chest=(-10, 0, 2), head=(-12, 1, -1),
                       arm__L=arm(.528, -.127, 1.273, 1, -.02, -.64, roll=33, curl=.08, spread=.43),
                       arm__R=arm(-.513, -.083, 1.285, -1, .03, -.66, roll=-28, curl=.09, spread=.43))
        return sequence(time, (0, GUARD), (.27, close), (.52, open_), (.68, open_), (1, GUARD))
    if clip.startswith(('channel_', 'charge_', 'uplink_')):
        return sustained(clip, time)
    raise KeyError(clip)


def sustained(clip, time):
    name, stage = clip.split('_')
    hold = {'channel': CHANNEL, 'charge': CHARGE, 'uplink': UPLINK}[name]
    neutral = NEUTRAL if name == 'uplink' else GUARD
    if stage == 'start':
        if name == 'channel':
            gather = modify(CHANNEL, arm__R=arm(-.325, -.30, 1.403, -1, .18, -.59, roll=-14, curl=.53),
                            arm__L=arm(.04, -.28, 1.292, 1, curl=.36))
        elif name == 'charge':
            gather = modify(CHARGE, chest=(10, -1, 22), arm__L=arm(.217, -.29, 1.235, 1, spread=.53),
                            arm__R=arm(-.423, -.213, 1.208, -1, curl=.38), head=(5, -6, 3))
        else:
            gather = modify(UPLINK, arm__L=arm(.16, -.243, 1.184, 1, curl=.18),
                            arm__R=arm(-.226, -.267, 1.211, -1, curl=.47), head=(14, 4, -13))
        return sequence(time, (0, neutral), (.42, gather), (1, hold))
    if stage in ('loop', 'hold'):
        s = wave(time)
        t = .5 - .5 * math.cos(TAU * time)
        hips = hold['hips']
        hand = hold['arm.L']
        return modify(hold, hips=(*hips[:2], hips[2] + .009 * s, *hips[3:]),
                      chest=tuple(a + b for a, b in zip(hold['chest'], (1.4 * s, .9 * s, 2.2 * s))),
                      head=tuple(a + b for a, b in zip(hold['head'], (3.4 * s, -.9 * s, 4.2 * t))),
                      arm__L=(*hand[:2], hand[2] + (.025 if name == 'uplink' else .011) * s,
                              *hand[3:9], hand[9] + .09 * s, hand[10]))
    if stage in ('end', 'release'):
        end = {
            'channel': modify(CHANNEL, hips=(-.025, -.029, -.034, 7, 2, 3), chest=(-7, 2, -7),
                              arm__R=arm(-.164, -.49, 1.438, -1, .14, -.65, roll=10, curl=.58)),
            'charge': modify(CHARGE, hips=(.04, -.104, -.13, 25, 7, 13), chest=(8, 2, -19),
                             arm__L=arm(.089, -.503, 1.261, 1, .04, -.68, roll=14, curl=.17, spread=.63),
                             arm__R=arm(-.208, -.524, 1.17, -1, .04, -.67, roll=-23, curl=.21, spread=.59)),
            'uplink': modify(UPLINK, head=(0, 0, 1),
                             arm__L=arm(.137, -.286, 1.383, 1, .11, -.7, curl=.15, spread=.37)),
        }[name]
        return sequence(time, (0, hold), (.34 if name != 'uplink' else .55, end), (1, neutral))
    broken = {
        'channel': modify(STUN, hips=(.026, .019, -.071, -11, -7, -12), chest=(-9, -6, 20), head=(-9, 11, -21),
                          arm__R=arm(-.42, -.161, 1.199, -1, -.02, -.73, roll=13, curl=.1, spread=.56)),
        'charge': modify(CHARGE, hips=(-.02, .025, -.082, 4, 4, 1), head=(24, 0, 4),
                         arm__L=arm(.265, -.151, 1.13, 1, curl=.08, spread=.57),
                         arm__R=arm(-.329, -.134, 1.06, -1, curl=.12, spread=.47)),
        'uplink': modify(UPLINK, chest=(7, 0, -14), head=(-6, 1, 14),
                         arm__L=arm(.285, -.208, 1.19, 1, curl=.53),
                         arm__R=arm(-.326, -.201, 1.223, -1, curl=.45)),
    }[name]
    return sequence(time, (0, hold), (.26 if name == 'channel' else .44, broken), (1, neutral))


def kneel(front=True):
    if front:
        return modify(
            CROUCH, hips=(-.02, -.041, -.412, 33, 11, -9), chest=(12, 7, -4), head=(-9, -12, 8),
            leg__L=leg(.165, -.339, yaw=12), leg__R=leg(-.149, .475, .135, -53, -18, 10),
            arm__L=arm(.224, -.472, .147, 1, -.25, -.28, curl=.08, spread=.48),
            arm__R=arm(-.242, -.539, .144, -1, -.14, -.23, curl=.13, spread=.42),
        )
    return modify(
        CROUCH, hips=(-.038, -.115, -.51, -17, 12, 22), spine_01=(17, 8, 10), chest=(23, 4, -12),
        head=(-12, -8, -11), leg__L=leg(.179, -.375, yaw=12), leg__R=leg(-.178, -.251, yaw=-18),
        arm__R=arm(-.242, .139, .12, -1, .15, -.52, roll=-27, curl=.09, spread=.42),
        arm__L=arm(.226, -.41, .397, 1, .03, -.71, roll=12, curl=.32),
    )


def prone_motion(clip, time):
    back = clip.endswith('_back')
    floor = BACK_FLOOR if back else FRONT_FLOOR
    dead = DEAD_BACK if back else DEAD_FRONT
    if clip.startswith('dead_'):
        return dead
    if clip.startswith('prone_'):
        breath = wave(time)
        return modify(floor, chest=tuple(a + b for a, b in zip(floor['chest'], (2.2 * breath, -.7 * breath, .5 * breath))),
                      head=tuple(a + b for a, b in zip(floor['head'], (.75 * breath, 0, -.5 * breath))))
    if clip.startswith('getup_'):
        support = kneel(not back)
        if back:
            roll = modify(
                BACK_FLOOR, hips=(-.065, -.144, -.695, -65, 11, 28),
                leg__L=leg(.124, -.547, .109, 0, 10), leg__R=leg(-.194, -.631, .151, 24, -20),
                arm__R=arm(-.272, .157, .091, -1, .12, .21, curl=.06, spread=.45),
                arm__L=arm(.137, -.012, .382, 1, .22, -.3, curl=.29),
            )
            rising = modify(CROUCH, hips=(-.03, -.11, -.267, 29, 0, 9), leg__L=leg(.166, -.375),
                            leg__R=leg(-.157, -.062), arm__L=arm(.213, -.341, .781, 1))
        else:
            roll = modify(
                FRONT_FLOOR, hips=(0, .185, -.689, 72, 2, -9),
                chest=(-15, 3, 2), head=(-21, -11, 12),
                leg__R=leg(-.157, .80, .218, -20, -15),
                arm__R=arm(-.24, -.32, .106, -1, 0, -.08, curl=.08, spread=.40),
            )
            rising = modify(CROUCH, hips=(.004, -.13, -.253, 28, -3, -4), leg__L=leg(.166, -.339),
                            leg__R=leg(-.158, .082), arm__L=arm(.218, -.336, .80, 1))
        return sequence(time, (0, floor), (.21, roll), (.52, support), (.78, rising), (1, GUARD))

    if back:
        recoil = modify(
            GUARD, hips=(-.019, .068, -.129, -26, -9, 15), spine_02=(-19, -8, 8),
            head=(-19, 11, -10), arm__L=arm(.413, -.276, 1.334, 1, .09, -.82, curl=.11, spread=.49),
            arm__R=arm(-.424, .133, 1.189, -1, -.34, -.24, curl=.10, spread=.42),
            leg__L=leg(.151, -.18), leg__R=leg(-.142, .212, .126, 8), jaw=(13, 0, 0),
        )
        slip = modify(
            BACK_FLOOR, hips=(-.021, -.141, -.465, -41, -8, 11),
            leg__L=leg(.163, -.51, .191, 3), leg__R=leg(-.151, -.442, .229, 27),
            arm__L=arm(.386, -.298, .77, 1, .08, -.19, curl=.12, spread=.57),
            arm__R=arm(-.342, .142, .384, -1, .13, -.01, curl=.09, spread=.38),
        )
    else:
        recoil = modify(
            GUARD, hips=(.04, -.064, -.143, 27, -11, -12), spine_02=(13, 8, 4),
            head=(18, -2, 15), arm__L=arm(.321, -.361, 1.13, 1, .07, -.65, curl=.16, spread=.56),
            arm__R=arm(-.396, -.15, 1.074, -1, .14, -.53, curl=.23, spread=.52),
            leg__L=leg(.136, -.249), leg__R=leg(-.168, .14, .143, 12), jaw=(12, 0, 0),
        )
        slip = modify(kneel(), hips=(.007, .027, -.478, 47, -8, -11), chest=(16, 4, 1),
                      arm__L=arm(.231, -.498, .157, 1, .03, -.06, curl=.07, spread=.47))
    if clip.startswith('knockdown_'):
        return sequence(time, (0, GUARD), (.23, recoil), (.62, slip), (.84, floor), (1, floor))
    final = dead
    body_contact = .72 if back else .66
    return sequence(time, (0, GUARD), (.12, recoil), (.47, slip),
                    (body_contact, blend(floor, final, .42)), (.93, final), (1, final))


def react(clip, time):
    if clip.startswith(('knockdown_', 'prone_', 'getup_', 'death_', 'dead_')):
        return prone_motion(clip, time)
    if clip.startswith('hit_'):
        dx, dy = travel(clip[-1])
        envelope = pulse(time, 0, .19, .89) - .20 * pulse(time, .44, .68, 1)
        direction = {'f': (10, -3, 7), 'b': (-13, 2, -4), 'l': (0, -14, -15), 'r': (2, 16, 13)}[clip[-1]]
        a, b, c = (angle * envelope for angle in direction)
        return modify(
            NEUTRAL, spine_02=(a * .57, b * .48, c * .38), chest=(a, b, c), neck=(a * -.5, b * -.6, c *.31),
            head=(a * .82, b * .54, c * .58), jaw=(7 * envelope, 0, 0),
            arm__L=arm(.31 - dx * .114 * envelope, -.055 - dy * .12 * envelope, .965 + .092 * envelope, 1, curl=.22 + .26 * envelope),
            arm__R=arm(-.31 - dx * .088 * envelope, -.067 - dy * .078 * envelope, .973 + .052 * envelope, -1, curl=.22 + .17 * envelope),
        )
    if clip == 'stun_start':
        strike = modify(STUN, hips=(-.026, .04, -.11, -7, 10, -12), chest=(-14, 13, -24), head=(5, 19, -15),
                        arm__L=arm(.366, -.285, 1.204, 1, curl=.18, spread=.61))
        return sequence(time, (0, GUARD), (.22, strike), (.75, STUN), (1, STUN))
    if clip == 'stun_loop':
        s = wave(time)
        return modify(STUN, hips=(.019 + .024 * s, .025, -.082 + .01 * s, 10, -6 - 5 * s, 2),
                      head=(15 + 5 * s, 9 + 6 * s, -12 + 9 * s))
    if clip == 'stun_end':
        settle = modify(GUARD, hips=(-.014, -.038, -.084, 13, 2, 1), head=(9, -6, -8),
                        arm__L=arm(.287, -.277, 1.199, 1, curl=.24))
        return sequence(time, (0, STUN), (.39, settle), (1, GUARD))
    if clip == 'knockback':
        recoil = modify(KNOCK_AIR, hips=(0, .106, -.14, -29, -9, 8),
                        leg__L=leg(.127, -.13, .151), leg__R=leg(-.137, .16, .132))
        step = modify(CROUCH, hips=(.026, .087, -.102, -8, -5, 12), leg__L=leg(.132, -.138),
                      leg__R=leg(-.142, .322, .134, -7), arm__L=arm(.315, -.32, 1.11, 1),
                      arm__R=arm(-.404, .11, 1.082, -1))
        return sequence(time, (0, GUARD), (.21, recoil), (.45, step), (.70, blend(step, GUARD, .5)), (1, GUARD))
    if clip == 'knockup_start':
        impact = modify(GUARD, hips=(0, .018, -.073, 5, -4, 13), chest=(12, -9, 9), head=(12, 2, -8),
                        arm__L=arm(.32, -.304, 1.047, 1, curl=.2), arm__R=arm(-.31, -.325, 1.091, -1, curl=.24))
        return sequence(time, (0, GUARD), (.18, impact), (.56, KNOCK_AIR), (1, KNOCK_AIR))
    if clip == 'knockup_air':
        s = wave(time)
        return modify(KNOCK_AIR, chest=(-8, -7 + s * 5, 2 - s * 4),
                      hips=(-.014, .073, -.12, -27 + s * 8, -12 + s * 3, 13),
                      leg__L=leg(.223, -.091 - s * .039, .34 + s * .27, 16, 23),
                      leg__R=leg(-.146, -.257 + s * .083, .238 + s * .065, 13, -17))
    if clip == 'sleep_start':
        yawning = modify(NEUTRAL, hips=(.015, .029, -.047, 9, -8, -13), chest=(-12, 7, -8), head=(-15, 6, -9),
                         arm__R=arm(-.125, -.18, 1.414, -1, .31, -.59, curl=.64), jaw=(14, 0, 0))
        return sequence(time, (0, NEUTRAL), (.27, yawning), (.68, blend(CROUCH, SLEEP, .51)), (1, SLEEP))
    if clip == 'sleep_loop':
        s = wave(time)
        return modify(SLEEP, chest=(7 + 2.6 * s, 7, -9), head=(24 + 2 * s, -9 - 1.6 * s, 10))
    if clip == 'sleep_end':
        awaken = modify(SLEEP, hips=(-.012, .06, -.357, 19, 9, -5), head=(-14, -8, 19),
                        arm__R=arm(-.186, -.20, .954, -1, curl=.36), jaw=(6, 0, 0))
        return sequence(time, (0, SLEEP), (.23, awaken), (.62, CROUCH), (1, GUARD))
    if clip == 'respawn':
        initialize = modify(CROUCH, hips=(0, -.017, -.32, 15, 0, 6), head=(21, 0, 1),
                            arm__L=arm(.223, -.109, .773, 1, curl=.61),
                            arm__R=arm(-.228, -.104, .76, -1, curl=.67))
        spread = modify(GUARD, chest=(-11, 0, -6), head=(-14, 2, 5), hips=(0, .012, .016, -11, 0, 0),
                        arm__L=arm(.456, -.149, 1.238, 1, curl=.11, spread=.51),
                        arm__R=arm(-.46, -.141, 1.19, -1, curl=.14, spread=.5))
        return sequence(time, (0, initialize), (.26, CROUCH), (.63, spread), (.82, NEUTRAL), (1, GUARD))
    raise KeyError(clip)


def social(clip, time):
    if clip == 'greet':
        raised = modify(NEUTRAL, hips=(.027, .014, -.031, 2, -6, -9), chest=(-2, -7, 8), head=(-4, 9, -9),
                        arm__L=arm(.329, -.188, 1.493, 1, .08, -.6, -11, -29, 13, .075, .49))
        swing = 31 * wave((time - .26) * 3.6)
        wave_pose = modify(raised, arm__L=arm(.329 + .057 * wave((time - .26) * 3.6), -.188, 1.493,
                                             1, .08, -.6, -11, -29, 13 + swing, .075, .49))
        return sequence(time, (0, NEUTRAL), (.26, wave_pose), (.71, wave_pose), (1, NEUTRAL))
    if clip == 'victory':
        collect = modify(GUARD, hips=(.019, -.004, -.101, 10, -4, 15), head=(18, -7, -13),
                         arm__L=arm(.128, -.224, 1.21, 1, curl=.68), arm__R=arm(-.201, -.248, 1.137, -1, curl=.72))
        lift = modify(NEUTRAL, hips=(.018, -.037, .003, -14, -13, -8), chest=(-7, -12, 6), head=(-9, 10, -12),
                      arm__L=arm(.324, -.039, 1.792, 1, .24, .19, -14, -15, 29, .78, .08),
                      arm__R=arm(-.185, -.211, 1.26, -1, curl=.72), jaw=(10, 0, 0),
                      leg__L=leg(.149, -.139, .128, 22), leg__R=leg(-.172, .04))
        salute = modify(NEUTRAL, chest=(0, 1, -6), head=(-8, 6, -4),
                        arm__L=arm(.126, -.188, 1.556, 1, .08, -.82, curl=.31, spread=.25),
                        arm__R=arm(-.308, -.076, .985, -1), jaw=(3, 0, 0))
        return sequence(time, (0, GUARD), (.18, collect), (.41, lift), (.59, salute), (.81, salute), (1, NEUTRAL))
    if clip == 'defeat':
        exhale = modify(NEUTRAL, hips=(-.04, .008, -.078, 9, 8, -5), spine_02=(12, 2, 5),
                        chest=(14, 5, -3), head=(26, -8, 4), jaw=(4, 0, 0),
                        arm__L=arm(.172, -.224, 1.401, 1, .23, -.52, roll=-9, curl=.36),
                        arm__R=arm(-.257, -.108, .958, -1, curl=.14))
        resign = modify(exhale, hips=(-.024, .022, -.062, 7, 5, -4), head=(17, -6, 13),
                        arm__L=arm(.232, -.151, 1.07, 1, curl=.22), jaw=(0, 0, 0))
        return sequence(time, (0, GUARD), (.22, NEUTRAL), (.48, exhale), (.65, exhale), (.88, resign), (1, NEUTRAL))
    raise KeyError(clip)


def dialogue_pose(seconds, duration):
    brace = modify(DIALOGUE, hips=(.014, -.034, -.042, 4, -3, 8), chest=(5, 2, -9), head=(5, 1, 5),
                   arm__L=arm(.126, -.243, 1.147, 1, .08, -.72, roll=14, curl=.35, spread=.33),
                   arm__R=arm(-.278, -.139, 1.079, -1, curl=.41))
    scan = modify(brace, head=(-4, 3, 24), neck=(-3, -2, 12), chest=(4, -1, 8),
                  arm__L=arm(.207, -.216, 1.085, 1, .08, -.65, roll=17, curl=.29, spread=.19))
    reassure = modify(DIALOGUE, chest=(-6, 1, 2), head=(-6, 2, -1),
                      arm__L=arm(.221, -.323, 1.157, 1, .16, -.73, roll=20, curl=.09, spread=.37),
                      arm__R=arm(-.239, -.243, 1.095, -1, .19, -.64, roll=-17, curl=.13, spread=.25))
    relief = modify(DIALOGUE, hips=(.018, .024, -.020, -3, -2, 2), chest=(-4, 0, 1), head=(-6, 5, 0),
                    arm__R=arm(-.282, -.159, 1.03, -1, curl=.21))
    indicate = modify(brace, hips=(.032, -.03, -.047, 5, -4, 11), chest=(3, -8, 15), head=(0, 8, 25),
                      arm__L=arm(.390, -.395, 1.301, 1, .03, -.8, pitch=-8, roll=-24, yaw=11, curl=.65, spread=.15),
                      arm__R=arm(-.292, -.122, 1.008, -1, curl=.33), extra=(0, 1, 0))
    resolve = modify(DIALOGUE, hips=(-.016, -.023, -.033, 3, 1, 0), chest=(1, 1, -7), head=(3, 0, -2),
                     arm__L=arm(.118, -.255, 1.14, 1, .09, -.69, roll=13, curl=.34, spread=.23),
                     arm__R=arm(-.273, -.176, 1.145, -1, .11, -.72, curl=.48, spread=.09))
    body = sequence(seconds, (0, DIALOGUE), (.55, brace), (1.5, brace), (2.54, scan), (3.36, DIALOGUE),
                    (4.83, reassure), (5.5, reassure), (6.19, relief), (7.79, DIALOGUE), (8.60, brace),
                    (9.23, indicate), (9.92, indicate), (10.65, DIALOGUE), (11.23, relief),
                    (12.13, resolve), (12.68, resolve), (duration, DIALOGUE))
    breath = wave(seconds / 3.52) * math.sin(math.pi * seconds / duration)
    return modify(body, chest=tuple(x + y for x, y in zip(body['chest'], (1.25 * breath, .4 * breath, 0))))


def motion(clip, time, duration):
    if clip.startswith('idle_'):
        out = idle(clip, time)
    elif clip.startswith(('walk_', 'run_', 'sprint_', 'turn_', 'pivot_', 'dash_', 'jump_', 'blink_')) or clip in (
        'start_f', 'stop_f', 'fall', 'land_heavy',
    ):
        out = actions_travel(clip, time)
    elif clip.startswith(('melee_', 'ranged_', 'cast_', 'channel_', 'charge_', 'uplink_', 'aim_')) or clip in ('reload', 'deploy'):
        out = action_combat(clip, time)
    elif clip in ('greet', 'victory', 'defeat'):
        out = social(clip, time)
    elif clip == 'dialogue':
        out = dialogue_pose(time * duration, duration)
    else:
        out = react(clip, time)
    amplitude = 1.0 if clip.startswith(('run_', 'sprint_', 'dash_', 'knock')) else .38
    if clip.startswith(('death_', 'dead_', 'aim_')):
        return out
    cable = (amplitude * 6 * wave(time - .08), 2.3 * wave(time + .18), -amplitude * 5 * wave(time - .16),
             amplitude * 11 * wave(time - .16), 3.1 * wave(time + .04), amplitude * 7 * wave(time - .26))
    return modify(out, cable=cable)


class Retargeter:
    """Solve authored anatomical space targets through actual rest-pose lengths."""

    def __init__(self, rig):
        self.rest = {b.name: b.matrix_local.copy() for b in rig.data.bones if b.use_deform}
        self.rest_rotation = {name: value.to_quaternion() for name, value in self.rest.items()}
        self.parents = {b.name: b.parent.name if b.parent else None for b in rig.data.bones if b.use_deform}
        self.relative = {}
        for name, local in self.rest.items():
            parent = self.parents[name]
            self.relative[name] = self.rest[parent].inverted() @ local if parent else local
        self.length = {bone.name: bone.length for bone in rig.data.bones if bone.use_deform}
        self.cached = {}
        self.offsets = {}
        self.angles = {}

    def relative_world(self, name):
        parent = self.parents[name]
        return self.world(parent) @ self.relative[name] if parent else self.relative[name]

    def world(self, name):
        if name not in self.cached:
            matrix = self.relative_world(name)
            if name in self.angles:
                matrix = matrix @ self.angles[name].to_matrix().to_4x4()
            else:
                matrix = matrix.copy()
            if name in self.offsets:
                matrix.translation += self.relative_world(name).to_quaternion() @ self.offsets[name]
            self.cached[name] = matrix
        return self.cached[name]

    def local(self, name, angle=None, offset=None):
        if name in self.rest:
            if angle is not None:
                self.angles[name] = angle
            if offset is not None:
                self.offsets[name] = Vector(offset)
            self.cached.clear()

    def anatomical(self, name, angles=(0, 0, 0), offsets=None):
        if name not in self.rest:
            return
        rest = self.rest_rotation[name]
        local_offset = rest.inverted() @ Vector(offsets) if offsets is not None else None
        self.local(name, rest.inverted() @ euler(angles) @ rest, local_offset)

    def orient(self, name, world_rotation):
        before_local = self.relative_world(name).to_quaternion()
        self.local(name, before_local.inverted() @ world_rotation)

    def orient_along(self, name, direction):
        current = self.world(name).to_quaternion()
        rotation = (current @ AXES[1]).rotation_difference(direction.normalized())
        self.orient(name, rotation @ current)

    def place(self, name, world_matrix):
        if name in self.rest:
            local = self.relative_world(name).inverted() @ world_matrix
            self.local(name, local.to_quaternion(), local.translation)

    def chain(self, upper, lower, target, pole):
        origin = self.world(upper).translation
        distance_vector = Vector(target) - origin
        direction = distance_vector.normalized() if distance_vector.length > .001 else Vector((0, 0, -1))
        a, b = self.length[upper], self.length[lower]
        distance = clamp(distance_vector.length, abs(a - b) + .004, a + b - .002)
        actual_target = origin + distance * direction
        pole = Vector(pole)
        bend = pole - direction * pole.dot(direction)
        if bend.length_squared < .001:
            bend = direction.orthogonal()
        bend.normalize()
        projected = (a * a + distance * distance - b * b) / (2 * distance)
        height = math.sqrt(max(0, a * a - projected * projected))
        joint = origin + direction * projected + bend * height
        self.orient_along(upper, joint - origin)
        self.orient_along(lower, actual_target - joint)

    def aim_arm(self, pose):
        yaw, pitch, amount = pose['aim']
        if amount < .001:
            return pose['arm.R'], pose['arm.L']
        yaw, pitch = map(RAD, (yaw, pitch))
        side = Vector((math.cos(yaw), math.sin(yaw), 0))
        shoot = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        shoulder = self.world('upper_arm.R').translation
        shoulder_to_elbow = (shoot + side * -.20 + Vector((0, 0, -.24))).normalized()
        elbow = shoulder + shoulder_to_elbow * self.length['upper_arm.R']
        muzzle_wrist = elbow + shoot * self.length['forearm.R']
        axis = (muzzle_wrist - shoulder).normalized()
        pole = elbow - shoulder - (elbow - shoulder).dot(axis) * axis
        support = elbow + shoot * .13 + side * .077 + Vector((0, 0, -.073))
        right = arm(*muzzle_wrist, *pole.normalized(), pitch=4, roll=-5, curl=pose['arm.R'][9], spread=.08)
        left = arm(*support, *side, roll=27, curl=.35, spread=.11)
        return mix(pose['arm.R'], right, amount), mix(pose['arm.L'], left, amount)

    def foot(self, name, target):
        # Toe and heel pitch are separate from the knee pole. A zero pitch keeps
        # the foot orientation invariant even while the pelvis changes height.
        self.chain(f'thigh.{name}', f'shin.{name}', target[:3], target[6:9])
        pitch, yaw, toe = target[3:6]
        angles = euler((pitch, 0, yaw))
        self.orient(f'foot.{name}', angles @ self.rest_rotation[f'foot.{name}'])
        self.anatomical(f'toe.{name}', (toe, 0, 0))

    def hand(self, side, target, index_point=0, support=False):
        wrist = f'hand.{side}'
        self.chain(f'upper_arm.{side}', f'forearm.{side}', target[:3], target[3:6])
        self.anatomical(wrist, target[6:9])
        if support:
            initial = self.world(wrist).to_quaternion()
            vector = initial @ AXES[1]
            if vector.xy.length > .002:
                vector.z = -.12
                self.orient(wrist, (initial @ AXES[1]).rotation_difference(vector.normalized()) @ initial)
        curl, spread = target[9:11]
        sign = 1 if side == 'L' else -1
        for digit_index, digit in enumerate(DIGITS):
            amount = curl * (1 - index_point) if side == 'L' and digit == 'index' else curl
            for segment, strength in enumerate((1.02, 1.30, .88), 1):
                name = f'{digit}_{segment:02d}.{side}'
                fan = (.29, .16, .03, -.14, -.26)[digit_index] * spread if segment == 1 else 0
                strength *= .54 if digit == 'thumb' else 1
                self.local(name, Euler((fan, 0, sign * strength * amount), 'XYZ').to_quaternion())

    def solve(self, pose, facial, clip, time):
        self.angles.clear()
        self.offsets.clear()
        self.cached.clear()
        pelvis = pose['hips']
        self.anatomical('pelvis', pelvis[3:], pelvis[:3])
        if clip.startswith(('walk_', 'run_', 'sprint_')):
            # Reach the requested sole contact without letting the knee solver
            # silently raise a planted ankle to fit the available leg length.
            maximum_drop = 0.0
            for side in SIDES:
                hip = self.world(f'thigh.{side}').translation
                target = Vector(pose[f'leg.{side}'][:3])
                horizontal = (hip - target).xy.length
                length = self.length[f'thigh.{side}'] + self.length[f'shin.{side}'] - .012
                maximum_z = target.z + math.sqrt(max(.025, length * length - horizontal * horizontal))
                maximum_drop = max(maximum_drop, hip.z - maximum_z)
            if maximum_drop:
                self.anatomical('pelvis', pelvis[3:], (pelvis[0], pelvis[1], pelvis[2] - maximum_drop))
        for name in ('spine_01', 'spine_02', 'chest', 'neck', 'head', 'clavicle.L', 'clavicle.R'):
            self.anatomical(name, pose[name])
        for side in SIDES:
            self.foot(side, pose[f'leg.{side}'])
        right, left = self.aim_arm(pose)
        self.hand('R', right, support=right[2] < .21 and right[5] > -.35)
        cell_weight, *cell_offset = pose['cell']
        right_cell = None
        if 'prop_cell' in self.rest:
            right_cell = self.world('forearm.R') @ self.rest['forearm.R'].inverted() @ self.rest['prop_cell']
            if cell_weight > .001:
                cell_position = right_cell.translation + Vector(cell_offset)
                palm_delta = Vector((.073, .028, .029))
                left = (*mix(left[:3], cell_position + palm_delta, cell_weight), *left[3:])
        self.hand('L', left, index_point=pose['extra'][1], support=left[2] < .21 and left[5] > -.35)
        if right_cell is not None:
            if cell_weight > .001:
                right_cell.translation += Vector(cell_offset)
                cell_turn = euler((25 * cell_offset[1], -67 * cell_offset[0], 83 * cell_offset[0]))
                right_cell = Matrix.Translation(right_cell.translation) @ (cell_turn @ right_cell.to_quaternion()).to_matrix().to_4x4()
            self.place('prop_cell', right_cell)
        if 'prop_beacon' in self.rest:
            beacon_weight, *center = pose['beacon']
            beacon = self.world('pelvis') @ self.rest['pelvis'].inverted() @ self.rest['prop_beacon']
            if beacon_weight > .001:
                place = min(1, beacon_weight)
                location = Vector(center)
                rotation = euler((-9 * (2 - beacon_weight), 16 * (2 - beacon_weight), 9 * (2 - beacon_weight)))
                flight = Matrix.Translation(location) @ (rotation @ self.rest_rotation['prop_beacon']).to_matrix().to_4x4()
                beacon = Matrix.Translation(beacon.translation.lerp(location, place)) @ beacon.to_quaternion().slerp(
                    flight.to_quaternion(), place).to_matrix().to_4x4()
            self.place('prop_beacon', beacon)
        self.anatomical('cable_01', pose['cable'][:3])
        self.anatomical('cable_02', pose['cable'][3:])
        self.local('jaw', euler(pose['jaw']))
        self.apply_face(facial, clip, time, pose)
        self.anatomical('root', offsets=pose['root'])
        return self.angles, self.offsets

    def apply_face(self, facial, clip, time, pose):
        if facial is not None:
            for name, channels in facial.items():
                self.local(name, euler(channels.get('rotation', (0, 0, 0))), channels.get('location'))
            return
        pitch = pose['aim'][1] * .34
        yaw = pose['aim'][0] * .24
        for side in SIDES:
            self.local(f'eye.{side}', euler((pitch, 0, yaw)))
        blink = 0
        if clip.startswith('idle_'):
            blink = pulse(time, .421, .454, .500)
        if clip.startswith(('sleep_', 'death_', 'dead_')):
            blink = (ease((time - .24) / .42) if clip.endswith('start') else 1 - ease(time / .32)
                     if clip.endswith('end') else ease((time - .28) / .51) if clip.startswith('death_') else 1)
        for side in SIDES:
            for lid, channels in CLOSED_EYE.items():
                rotation = euler(tuple(component * blink for component in channels.get('rotation', (0, 0, 0))))
                position = tuple(component * blink for component in channels.get('location', (0, 0, 0)))
                self.local(f'{lid}.{side}', rotation, position)


def collect_tracks(retargeter, entry, facial_samples):
    clip = entry['id']
    duration = entry['duration_seconds']
    frame_count = entry['frame_count']
    relative = frame_count - 1
    step = 2 if relative < 65 else 3 if relative < 180 else 4
    markers = {event['frame'] - 1 for event in entry['event_markers']}
    frames = sorted(set(range(0, frame_count, step)) | {relative} | markers)
    base = {}
    angles_by_bone = {}

    def add(rotation, location, index, only_facial=False):
        names = rotation.keys() | location.keys() if only_facial else retargeter.rest.keys()
        for name in names:
            if only_facial and name not in facial_samples[index]:
                continue
            if name in facial_samples.get(index, {}) and not only_facial:
                continue
            if name in rotation or not only_facial:
                last = angles_by_bone.get(name)
                source = rotation.get(name, Quaternion())
                angular = source.to_euler('XYZ', last) if last is not None else source.to_euler('XYZ')
                angles_by_bone[name] = angular
                base.setdefault((name, 'rotation_euler'), []).append((index + 1, tuple(angular)))
            if name in location or not only_facial:
                base.setdefault((name, 'location'), []).append((index + 1, tuple(location.get(name, (0, 0, 0)))))

    for index in frames:
        time = index / relative if relative else 0
        angles, offsets = retargeter.solve(motion(clip, time, duration), facial_samples.get(index), clip, time)
        add(angles, offsets, index)
    if facial_samples:
        for index in sorted(facial_samples):
            angles = {name: euler(channels.get('rotation', (0, 0, 0))) for name, channels in facial_samples[index].items()
                      if name in retargeter.rest}
            positions = {name: Vector(channels.get('location', (0, 0, 0))) for name, channels in facial_samples[index].items()
                         if name in retargeter.rest}
            add(angles, positions, index, only_facial=True)
    return base


def make_curves(rig, name, tracks, end, markers, artist=False):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    action.use_frame_range = True
    action.frame_start = 1
    action.frame_end = end
    slot = action.slots.new('OBJECT', rig.name)
    layer = action.layers.new('Authored Poses' if artist else '30 FPS Bake')
    channelbag = layer.strips.new(type='KEYFRAME').channelbag(slot, ensure=True)
    for (bone, channel), samples in sorted(tracks.items()):
        if bone != 'root' and all(abs(value) < .000003 for _, axis in samples for value in axis):
            continue
        for index in range(3):
            fcurve = channelbag.fcurves.new(f'pose.bones["{bone}"].{channel}', index=index, group_name=bone)
            fcurve.keyframe_points.add(len(samples))
            coordinates = [value for frame, axis in samples for value in (frame, axis[index])]
            fcurve.keyframe_points.foreach_set('co', coordinates)
            # Blender defaults newly allocated keyframes to Bezier. Linear interpolation
            # preserves the authored IK targets between consecutive contact samples.
            for point in fcurve.keyframe_points:
                point.interpolation = 'LINEAR'
            fcurve.update()
    for marker in markers:
        point = action.pose_markers.new(marker['name'])
        point.frame = marker['frame']
    if artist:
        action.asset_mark()
    return action, channelbag


def bake_action(rig, source, filename=None, markers=None):
    """Resample edited source curves; retains all source curve paths and markers."""
    end = int(source.frame_end)
    source_slot = source.slots[0]
    channelbag = source.layers[0].strips[0].channelbag(source_slot)
    baked = bpy.data.actions.new(filename or f'BAKED_{source.name}')
    baked.use_fake_user = True
    baked.use_frame_range = True
    baked.use_cyclic = source.use_cyclic
    baked.frame_start, baked.frame_end = source.frame_start, end
    slot = baked.slots.new('OBJECT', rig.name)
    layer = baked.layers.new('30 FPS Bake')
    baked_curves = layer.strips.new(type='KEYFRAME').channelbag(slot, ensure=True).fcurves
    frames = list(range(int(source.frame_start), end + 1))
    for curve in channelbag.fcurves:
        group = curve.group.name if curve.group else ''
        entry = baked_curves.new(curve.data_path, index=curve.array_index, group_name=group)
        entry.keyframe_points.add(len(frames))
        entry.keyframe_points.foreach_set('co', [value for frame in frames for value in (frame, curve.evaluate(frame))])
        for point in entry.keyframe_points:
            point.interpolation = 'LINEAR'
        entry.update()
    for marker in markers if markers is not None else source.pose_markers:
        name, frame = (marker['name'], marker['frame']) if isinstance(marker, dict) else (marker.name, marker.frame)
        baked.pose_markers.new(name).frame = frame
    return baked


def activate(rig, action):
    if not rig.animation_data:
        rig.animation_data_create()
    for bone in rig.pose.bones:
        if bone.bone.use_deform:
            bone.rotation_mode = 'XYZ'
            bone.rotation_euler = (0, 0, 0)
            bone.location = (0, 0, 0)
            bone.scale = (1, 1, 1)
    rig.animation_data.action = action
    rig.animation_data.action_slot = action.slots[0]


def build_actions(rig, project):
    project = Path(project)
    entries = animation_entries(project)
    alignment = read_alignment(project)
    face_rows = alignment.get('frames', ())
    face_names = {name for row in face_rows for name in row['bones']}
    input_face = {int(row['frame']): {name: row['bones'].get(name, {}) for name in face_names}
                  for row in face_rows}
    retargeter = Retargeter(rig)
    for entry in entries:
        clip = entry['id']
        source_name, bake_name = entry['source_action'], entry['baked_action']
        stale = [action for name in (source_name, bake_name) if (action := bpy.data.actions.get(name))]
        for action in stale:
            bpy.data.actions.remove(action)
        tracks = collect_tracks(retargeter, entry, input_face if clip == 'dialogue' else {})
        source, _ = make_curves(rig, source_name, tracks, entry['frame_end'], entry['event_markers'], artist=True)
        source.use_cyclic = entry['loop']
        source.asset_data.description = entry['required_behavior']
        source.asset_data.tags.new(entry['form'])
        bake_action(rig, source, bake_name, entry['event_markers'])
    add_review_actions(rig, retargeter)
    bpy.context.scene.render.fps = SAMPLE_RATE
    activate(rig, bpy.data.actions['idle_relaxed'])
    return write_manifest(project, entries)


def add_review_actions(rig, retargeter):
    review = {
        'review_overhead_reach': modify(
            NEUTRAL, hips=(.02, -.02, -.015, -4, -3, 0), chest=(-9, 5, 2), head=(-23, 2, -5),
            clavicle__L=(-7, -9, 3), clavicle__R=(-6, 7, -3),
            arm__L=arm(.287, -.105, 1.891, 1, .18, -.04, roll=16, curl=.12, spread=.49),
            arm__R=arm(-.389, -.117, 1.81, -1, .25, .13, roll=-13, curl=.17, spread=.44),
        ),
        'review_deep_squat': modify(
            CROUCH, hips=(.005, .128, -.467, 34, -3, 2), head=(-20, 4, 2),
            leg__L=leg(.185, -.13, yaw=18, pole_x=.27), leg__R=leg(-.176, -.104, yaw=-17, pole_x=-.29),
            arm__L=arm(.227, -.412, .872, 1, curl=.25), arm__R=arm(-.234, -.409, .875, -1, curl=.28),
        ),
        'review_crossed_reach': modify(
            GUARD, chest=(6, -4, 8), neck=(-4, 1, -8),
            arm__L=arm(-.223, -.25, 1.337, 1, .05, -.77, roll=21, curl=.34),
            arm__R=arm(.194, -.324, 1.201, -1, .06, -.76, roll=-19, curl=.45),
        ),
        'review_torso_twist': modify(
            GUARD, hips=(.012, .018, -.051, 2, -4, -21), spine_01=(1, 1, 20),
            spine_02=(-1, 1, 23), chest=(-3, -5, 27), neck=(0, 4, 10), head=(0, 0, 18),
            arm__L=arm(.345, .015, 1.223, 1, curl=.38), arm__R=arm(.006, -.333, 1.278, -1, curl=.37),
        ),
        'review_kneeling': modify(
            kneel(), hips=(.016, -.112, -.372, 17, 3, -2), chest=(-3, 0, 3), head=(-11, 0, 8),
            leg__L=leg(.142, -.378, yaw=9), leg__R=leg(-.129, .402, .112, -45, -12, 9),
            arm__L=arm(.15, -.344, .899, 1, .10, -.70, curl=.21),
            arm__R=arm(-.196, -.233, .846, -1, curl=.49),
        ),
        'review_planted_hand': modify(
            CROUCH, hips=(-.006, .087, -.519, 71, -3, -3), spine_01=(8, 0, 1),
            spine_02=(5, 0, 2), chest=(-1, -2, -4), neck=(-20, 0, 4), head=(-22, 4, -2),
            leg__L=leg(.16, -.185, yaw=14, pole_x=.26),
            leg__R=leg(-.156, .486, .129, -49, -13, 12, -.53, -.485, -.36),
            arm__L=arm(.270, -.475, .043, 1, .25, -.13, -13, -14, 7, .05, .48),
            arm__R=arm(-.294, -.381, .346, -1, .25, -.51, -3, -17, -11, .28, .14),
        ),
        'review_closed_grip': reload_action(.47),
    }
    for name, body in review.items():
        if old := bpy.data.actions.get(name):
            bpy.data.actions.remove(old)
        angles, offsets = retargeter.solve(body, None, name, 0)
        tracks = {(bone, 'rotation_euler'): [(1, value.to_euler('XYZ'))] for bone, value in angles.items()}
        tracks.update({(bone, 'location'): [(1, value)] for bone, value in offsets.items()})
        action, _ = make_curves(rig, name, tracks, 1, [], artist=True)
        action.asset_data.tags.new('deformation review')
        action.asset_data.description = name.removeprefix('review_').replace('_', ' ').capitalize()

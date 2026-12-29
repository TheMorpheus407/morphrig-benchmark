"""MORPHRIG clip: dialogue.  Lip shapes come from the phoneme alignment (dominance blending = coarticulation), acting is keyed on word times."""
import json, os
from mr_clips_util import *
import mr_face as FC

AUDIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'audio', 'dialogue_alignment.json')
IPA = {**dict.fromkeys('pbm', 'MBP'), **dict.fromkeys('fv', 'FV'), **dict.fromkeys('θð', 'TH'), **dict.fromkeys('tdnɾ', 'TDN'), **dict.fromkeys('lɫ', 'L'), **dict.fromkeys('sz', 'SZ'), **dict.fromkeys('ʃʒ', 'CHSH'), **dict.fromkeys('kɡgŋ', 'KG'), **dict.fromkeys('ɹrɜɚɝ', 'R'), 'w': 'W', 'j': 'EE',
       'æ': 'AE', 'a': 'AA', 'ɑ': 'AA', 'ɒ': 'OH', 'ʌ': 'UH', 'ə': 'UH', 'ɐ': 'UH', 'ɛ': 'EH', 'e': 'EH', 'ɪ': 'IH', 'i': 'EE', 'ɔ': 'OH', 'o': 'OH', 'u': 'OO', 'ʊ': 'OO', 'h': None, 'ʲ': 'EE', 'sil': 'sil'}
DIPH = {'aɪ': ('AA', 'IH'), 'aʊ': ('AA', 'OO'), 'eɪ': ('EH', 'EE'), 'ɔɪ': ('OH', 'IH'), 'oʊ': ('OH', 'OO'), 'əʊ': ('OH', 'OO'), 'tʃ': ('TDN', 'CHSH'), 'dʒ': ('TDN', 'CHSH')}
#            strength, onset lead (s), release (s)
DOM = {'MBP': (6.0, .050, .045), 'FV': (4.5, .055, .05), 'W': (2.6, .10, .07), 'OO': (2.0, .10, .08), 'OH': (1.7, .08, .08), 'CHSH': (2.4, .08, .07), 'TH': (2.4, .05, .05), 'L': (1.5, .05, .06), 'TDN': (.9, .045, .045), 'KG': (.55, .05, .05), 'SZ': (1.6, .055, .05), 'R': (1.4, .07, .06), 'AA': (1.6, .07, .08), 'AE': (1.6, .07, .08), 'EE': (1.4, .07, .07), 'IH': (1.1, .06, .06), 'EH': (1.3, .065, .07), 'UH': (1.0, .06, .06), 'sil': (.9, .10, .12)}

def load(): return json.load(open(AUDIO))

def viseme_track(d, fps=30):
    """per frame dict of mouth controls + the dominant viseme name"""
    ev = []
    for p in d['phonemes']:
        a, b, k = p['start'], p['end'], p['p']; st = 1.0 + (.18 if p.get('stress') == 1 else 0)
        if k in DIPH: m = a + (b - a) * .55; ev += [(DIPH[k][0], a, m, st), (DIPH[k][1], m, b, st * .85)]
        else:
            v = IPA.get(k, 'UH')
            if v: ev.append((v, a, b, st if v not in ('MBP', 'FV', 'sil') else 1.0))
    n = d['frames']; out, dom = [], []; keys = sorted({k for v in FC.VISEMES.values() for k in v})
    for f in range(n + 1):
        t = f / fps; W_, acc = 1e-4, dict.fromkeys(keys, 0.0); best = (0, 'sil')
        for v, a, b, st in ev:
            al, on, off = DOM[v]
            if t < a - .30 or t > b + .30: continue
            c0, c1 = a + min(.012, (b - a) * .25), b - (b - a) * .30; x = (c0 - t) / on if t < c0 else ((t - c1) / off if t > c1 else 0.0); D = al * math.exp(-(max(x, 0) ** 1.6) * 1.15)
            if v == 'sil' and b - a < .09: D *= .12                       # word gaps inside a phrase do not close the mouth
            W_ += D
            for k, w in FC.VISEMES[v].items(): acc[k] += D * w * (st if k in ('jaw', 'lower_down_l', 'lower_down_r', 'funnel') else 1)
            if D > best[0]: best = (D, v)
        v = {k: w / W_ for k, w in acc.items()}
        # p, b and m need lips that really meet, whatever the neighbouring vowels ask for: less jaw, and the seal takes up the rest of its opening
        k = max([0.0] + [float(np.interp(t, [a - .060, a - .012, b - (b - a) * .15, b + .030], [0, 1, 1, 0])) for n_, a, b, _ in ev if n_ == 'MBP']); k = k * k * (3 - 2 * k)
        if k > 0:
            for q in ('upper_up_l', 'upper_up_r', 'lower_down_l', 'lower_down_r', 'funnel'): v[q] = v.get(q, 0) * (1 - .95 * k)
            v['jaw'] = v.get('jaw', 0) * (1 - .55 * k); v['lip_seal'] = v.get('lip_seal', 0) * (1 - k) + k * min(v['jaw'] * FC.JAW_MAX / FC.SEAL_DEG, 1.1); v['lips_press'] = max(v.get('lips_press', 0), .75 * k)
        out.append({q: x for q, x in v.items() if x > .004}); dom.append(best[1])
    return out, dom

def env(f, a, b, up=8, dn=12): return float(np.clip((f - a) / up + .0, 0, 1) ** 2 * (3 - 2 * np.clip((f - a) / up, 0, 1)) * (1 - np.clip((f - b) / dn, 0, 1) ** 2 * (3 - 2 * np.clip((f - b) / dn, 0, 1))))

def register():
    d = load(); n = d['frames']; B = over(RELAX, eyes=(0, 0)); c = Clip('dialogue', n, base=B, end=B, entry='relaxed', exit_='relaxed', interrupt='any (audio fades)', group='social', desc='Spoken line about holding lane three and saving the network: easy confidence, a worried beat on the comm, then resolve. Phoneme-driven lips, gaze, breaths and word-timed gestures.')
    w = {}; [w.setdefault(x['word'].lower() + ('' if x['word'].lower() not in w else '_%d' % i), x) for i, x in enumerate(d['words'])]; T = lambda k, o=0: w[k]['start'] * 30 + o; E = lambda k, o=0: w[k]['end'] * 30 + o
    # ---------------------------------------------------------------- face: visemes + emotion + blinks
    vis, dom = viseme_track(d); s = d['segments']; seg = [(x['start'] * 30, x['end'] * 30) for x in s]; fin = E('home')
    blinks_ = [9, T('mine', 16), seg[1][0] - 9, seg[2][0] - 6, seg[2][1] + 7, seg[3][0] - 4, T('tonight', 22), T('through', 8), T('down', 14), fin + 20]; r = np.random.default_rng(11)
    for f in range(n + 1):
        v = vis[f]; q = dict(v); round_ = max(v.get('pucker', 0), v.get('funnel', 0)); add = lambda k, x: q.__setitem__(k, q.get(k, 0) + x)
        co = env(f, 2, seg[0][1] + 6, 10, 14); wo = env(f, seg[1][0] - 8, seg[3][0] - 8, 7, 9); re_ = env(f, seg[3][0] - 7, fin - 26, 7, 24); jo = env(f, T('network'), n - 14, 22, 14); m = 1 - .6 * round_
        for k, x in dict(smile_l=.16, smile_r=.30, cheek_raise_r=.16, squint_l=.12, squint_r=.16, brow_up_l=.22, dimple_r=.25).items(): add(k, x * co * (m if 'smile' in k else 1))
        for k, x in dict(brow_inner_l=.78, brow_inner_r=.66, brow_down_l=.18, brow_down_r=.24, squint_l=.16, squint_r=.20, frown_l=.26, frown_r=.22, chin_raise=.10).items(): add(k, x * wo * (m if 'frown' in k else 1))
        for k, x in dict(brow_down_l=.62, brow_down_r=.56, squint_l=.42, squint_r=.40, nose_wrinkle_l=.10, nose_wrinkle_r=.10).items(): add(k, x * re_)
        for k, x in dict(smile_l=.50, smile_r=.66, cheek_raise_l=.40, cheek_raise_r=.48, squint_l=.20, squint_r=.22, brow_up_l=.16, brow_up_r=.10, dimple_r=.3).items(): add(k, x * jo * (m if 'smile' in k else 1))
        for a, k, x, l in ((T('wait'), 'eye_wide', .45, 9), (T('packets'), 'brow_inner', .22, 10), (T('no'), 'brow_down', .30, 12), (T('tonight', 6), 'nose_wrinkle', .22, 10), (T('watch'), 'brow_up', .35, 12)): e = math.exp(-.5 * ((f - a) / (l * .5)) ** 2); add(k + '_l', x * e); add(k + '_r', x * e)
        if dom[f] == 'sil': add('lips_press', .18 * re_ * (seg[3][1] + 4 < f < seg[4][0] - 6)); add('jaw', .05 * max(math.exp(-.5 * ((f - (a - 6)) / 3.2) ** 2) for a, _ in seg))        # breath before a phrase
        b = max([0] + [float(np.interp(f - x, [-2, 0, 1, 4], [0, 1, .92, 0])) for x in blinks_]); q['blink_l'] = max(q.get('blink_l', 0), b); q['blink_r'] = max(q.get('blink_r', 0), b); c.k(f, face={k: min(x, 1.1) for k, x in q.items() if x > .003})
    c.notes['visemes'] = [[i, v] for i, v in enumerate(dom) if i == 0 or dom[i - 1] != v]
    # ---------------------------------------------------------------- gaze (yaw left, pitch down): fast saccades, small fixations
    g = [(0, (0, 0)), (seg[1][0] - 12, (0, 0)), (seg[1][0] - 9, (17, 6)), (T('wait', 10), (15, 7)), (T('the', -14), (16, 6)), (T('the', -11), (4, 13)), (T('dropping'), (5, 12)), (T('dropping', 3), (19, 4)), (T('another', 8), (18, 5)), (T('another', 11), (-13, 10)), (seg[3][0] - 7, (-12, 9)), (seg[3][0] - 4, (0, 0)), (seg[4][0] - 9, (0, 0)), (seg[4][0] - 6, (-16, -1)), (T('patch', 6), (-15, 0)), (T('patch', 9), (0, 0)), (T('down', 2), (0, 5)), (T('watch', -3), (0, 0)), (n, (0, 0))]
    for f, v in g: c.k(f, eyes=v)
    for f in range(20, n - 10, 23):
        if min(abs(f - a) for a, _ in g) > 8: base = [v for a, v in g if a <= f][-1]; j = r.uniform(-1.5, 1.5, 2); c.k(f, eyes=base); c.k(f + 2, eyes=(base[0] + j[0], base[1] + j[1])); c.k(f + 11, eyes=(base[0] + j[0], base[1] + j[1])); c.k(f + 13, eyes=base)
    # ---------------------------------------------------------------- head / torso: acting pose + nods on stressed syllables + breath
    hk = [(0, (0, .6, 1)), (T('lane'), (-3, 2, -2)), (T('mine'), (-5, 3, 3)), (T('hold'), (-1, 1, 1)), (seg[1][0] - 14, (0, 0, 0)), (seg[1][0] - 3, (3, 5, 14)), (T('wait', 14), (4, 6, 13)), (T('relay'), (6, 5, 7)), (T('dropping', 6), (3, 3, 12)), (T('one'), (5, -2, 9)), (T('another'), (7, -4, 3)), (seg[2][1] + 12, (10, -5, -7)), (seg[3][0] - 7, (9, -3, -5)), (T('no', 2), (-4, 0, 3)), (T('no', 7), (-3, 0, -5)), (T('no', 12), (-3, 0, 3)), (T('not', 4), (0, 2, -3)), (T('tonight', 8), (4, 2, -2)), (seg[3][1] + 12, (0, 0, -8)), (T('patch', 8), (-2, -3, 2)), (T('keep'), (1, -2, 3)), (T('down', 3), (9, 0, 0)), (T('watch', 3), (-6, 2, 0)), (T('bring'), (-3, 3, -3)), (T('home', 4), (4, 1, 0)), (fin + 14, (-4, 3, 2)), (n, (0, .6, 1))]
    st = [p['start'] * 30 + 2 for p in d['phonemes'] if p.get('stress') == 1]; hx, hv = [k[0] for k in hk], np.array([k[1] for k in hk], float); from mr_sdf import Curve1D; H = Curve1D(hx, hv)
    for f in list(range(0, n, 3)) + [n]:
        v = H(np.array([f]))[0]; nod = sum(math.exp(-.5 * ((f - a) / 2.6) ** 2) for a in st); k = 0 if f in (0, n) else 1; c.k(f, head=(v[0] + k * (2.3 * nod + .4 * math.sin(f * .19)), v[1] + k * .5 * math.sin(f * .11 + 1), v[2] + k * .6 * math.sin(f * .083)))
    tk = [(0, RELAX['torso']), (T('lane', -6), (-1, 2, 4)), (T('mine'), (1, 3, 7)), (T('hold'), (4, 1, 0)), (seg[1][0] - 12, (2.5, 1.6, 2)), (T('wait'), (6, 4, 9)), (T('relay'), (9, 4, 6)), (T('one'), (8, 0, -4)), (T('another', 6), (9, -2, -7)), (seg[2][1] + 14, (11, -1, -3)), (seg[3][0] - 8, (5, 0, 0)), (T('no', 3), (1, 0, 3)), (T('not'), (5, 0, 8)), (T('tonight', 8), (4, -2, -10)), (seg[3][1] + 12, (1, 0, -4)), (T('through'), (7, 2, 5)), (T('down', 4), (11, 1, 5)), (T('watch'), (3, 0, 0)), (T('bring', 6), (0, -1, -9)), (T('home', 4), (3, 0, -3)), (fin + 16, (0, 1, 2)), (n, RELAX['torso'])]
    for f, v in tk: c.k(f, torso=v)
    for a, _ in seg: c.k(a - 13, chest=(0, 0, 0), clav_r=(-1, 0)); c.k(a - 4, chest=(-2.6, 0, 0), clav_r=(2.2, 0)); c.k(a + 12, chest=(0, 0, 0), clav_r=(-1, 0))
    for f, v in [(T('mine'), (1.4, .4, -1.2, .5, 0, 2)), (seg[1][0] - 12, (.6, 0, -1.4, 0, 0, 0)), (T('wait', 4), (-1.8, -1.6, -1.8, -.5, -1, 3)), (T('one'), (-2.6, -1.0, -2.0, 1, -1, 0)), (seg[3][0] - 8, (-2.2, -1.2, -1.9, 1, 0, 0)), (T('no', 4), (0, 2.0, -1.2, 1.5, 0, 0)), (T('tonight', 8), (1.6, 2.4, -1.6, 2, 0, -3)), (T('through'), (.4, 2.8, -1.6, 2, 0, 1)), (T('down', 4), (.2, 3.0, -3.2, 3, 0, 1)), (T('bring', 6), (-1.2, 1.2, -1.2, 0, 0, -3)), (fin + 16, (-1.8, .2, -1.0, 0, 0, 0))]: c.k(f, cog=v)
    # ---------------------------------------------------------------- hands
    L = lambda f, spec, fi=None, cl=None: c.k(f, arm_l=spec, **({'fing_l': fi} if fi is not None else {}), **({'clav_l': cl} if cl is not None else {})); R = lambda f, spec, fi=None: c.k(f, arm_r=spec, **({'fing_r': fi} if fi is not None else {}))
    THREE = (.85, -.10, -.12, -.06, .98, .35, .8); L(T('lane', -8), B['arm_l'], 'relax', (0, 0)); L(T('three', -3), W((25, 31, 139), (-.12, .30, .94), (-.20, .93, -.28), (.8, -.3, -.6)), THREE, (4, 4)); L(T('three', 6), W((25, 32, 140.5), (-.12, .32, .94), (-.20, .93, -.28), (.8, -.3, -.6)), THREE)
    chest = W((6.5, 20.8, 131), (-.93, -.04, .36), (0, -1, .02), (.8, .1, -.6), 'chest'); L(T('mine', 2), chest, (.05, .05, .08, .1, .12, .2, .1), (2, 12)); L(T('mine', 14), chest, (.05, .05, .08, .1, .12, .2, .1)); L(T('hold'), W((14, 35, 122), (-.45, .62, .64), (-.35, -.62, -.70), (.8, -.4, -.5)), (.2, .3, .3, .3, .3, .3, .2), (2, 6)); L(T('hold', 6), W((13, 34, 119), (-.50, .60, .62), (-.35, -.62, -.70), (.8, -.4, -.5)), 'fist'); L(seg[0][1] + 6, W((14, 33, 117), (-.50, .62, .60), (-.35, -.62, -.70), (.8, -.4, -.5)), 'soft_fist'); L(seg[1][0] - 13, SW(8, 12, 40, 16, 8), 'relax', (0, 0))
    ear = lambda dx=0, dz=0: W((22.6 + dx, 8.0, 154.6 + dz), (-.72, -.42, .55), (-.62, -.20, -.76), (.75, .15, -.65), 'head'); PR = (.75, .02, .05, .92, .98, -.1, .7); L(T('wait', -1), ear(), PR, (12, 8)); 
    for i, f in enumerate(np.linspace(T('wait', 14), seg[3][0] - 10, 6)): L(f, ear(.5 * (i % 2), .3 * (i % 2)), PR if i % 2 else (.75, -.02, .0, .92, .98, -.1, .7), (12, 8))
    L(T('no', 4), W((26, 22, 118), (-.1, .8, .2), (-.8, -.1, -.5), (.8, -.5, -.5)), 'relax', (1, 2)); L(T('not'), SW(6, 12, 30, 14, 8), 'relax', (0, 0)); L(T('tonight', 14), SW(4, 11, 24, 14, 8)); L(T('patch', -4), SW(6, 14, 46, 14, 8)); up = W((21, 45, 117), (-.05, .96, .16), (-.10, -.14, .98), (.75, -.4, -.6)); L(T('patch', 8), up, 'open', (3, 12)); L(T('through', 6), W((21, 47, 118), (-.05, .96, .16), (-.10, -.14, .98), (.75, -.4, -.6)), 'open'); L(T('keep', 3), W((22, 44, 122), (-.10, .97, .10), (0, .06, -1), (.8, -.3, -.5)), 'flat', (4, 10)); L(T('down', 3), W((22, 45, 101), (-.10, .97, .06), (0, .02, -1), (.8, -.4, -.4)), 'flat', (0, 10)); L(T('down', 9), W((22, 45, 102.5), (-.10, .97, .06), (0, .02, -1), (.8, -.4, -.4)), 'flat'); L(T('watch', 5), SW(10, 13, 38, 14, 8), 'relax', (0, 0)); L(T('home', 10), SW(3, 10, 22, 14, 8)); L(fin + 24, B['arm_l'])
    R(T('mine'), SW(-2, 14, 30, 10, 6)); R(seg[1][0], SW(2, 13, 26, 10, 6)); R(T('relay', -4), W((-26, 26, 104), (.1, .95, .1), (.6, 0, -.8), (-.7, -.6, -.4)), 'relax'); R(T('dropping', -2), W((-23, 38, 120), (.12, .96, .18), (.25, .10, -.96), (-.75, -.35, -.6)), 'open'); R(T('dropping', 6), W((-23, 39, 107), (.12, .96, -.02), (.25, 0, -.97), (-.75, -.4, -.5)), 'open'); R(T('packets', 5), W((-23, 38, 112), (.12, .96, .1), (.25, 0, -.97), (-.75, -.4, -.5)))
    for k, x in (('one', -17), ('after', -26), ('another', -35)): R(T(k, -2), W((x, 41 - .25 * abs(x + 17), 116), (.25 + .01 * x, .95, .18), (.92, -.1, -.3), (-.75, -.35, -.6)), 'flat'); R(T(k, 2.5), W((x, 41.5 - .25 * abs(x + 17), 109), (.25 + .01 * x, .95, .02), (.92, -.1, -.3), (-.75, -.4, -.5)))
    R(seg[2][1] + 14, SW(8, 15, 40, 10, 6), 'relax'); R(seg[3][0] - 6, SW(2, 13, 28, 10, 6)); R(T('not', -3), W((-6, 34, 122), (.75, .62, .05), (.05, 0, -1), (-.75, -.1, -.6)), 'flat'); R(T('tonight', 5), W((-43, 32, 113), (-.35, .92, -.05), (.05, 0, -1), (-.7, -.5, -.5)), 'flat'); R(T('tonight', 13), W((-43, 30, 111), (-.35, .92, -.08), (.05, 0, -1), (-.7, -.5, -.5))); R(T('patch', 4), SW(4, 15, 34, 10, 6), 'relax'); R(T('down', 6), SW(4, 14, 32, 10, 6)); R(T('watch', 2), W((-24, 42, 132), (.25, .75, .62), (.55, -.55, -.60), (-.75, -.3, -.6)), 'open'); R(T('bring', 1), W((-22, 47, 134), (.20, .85, .48), (.55, -.55, -.60), (-.75, -.3, -.6)), 'open'); R(T('network', 2), W((-12, 34, 128), (.50, .55, .66), (.45, -.80, .05), (-.8, -.1, -.6)), 'fist'); th = W((-6.2, 24.0, 131.5), (.86, .02, .50), (.05, -1, .05), (-.8, .1, -.55), 'chest'); R(T('home', 2), th, 'fist'); R(T('home', 5), W((-6.6, 25.6, 131.5), (.86, .02, .50), (.05, -1, .05), (-.8, .1, -.55), 'chest'), 'fist'); R(fin + 8, th, 'fist'); R(fin + 26, SW(2, 13, 30, 10, 6), 'relax')
    c.ev(int(seg[0][0]), 'speech_begin').ev(int(seg[1][0]), 'emotion_shift_concern').ev(int(seg[3][0]), 'emotion_shift_resolve').ev(int(fin), 'speech_end'); c.plant('l', 0, n).plant('r', 0, n); c.notes['audio'] = 'dialogue.wav'

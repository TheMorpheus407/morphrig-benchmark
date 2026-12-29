"""MORPHRIG - quad cage construction helpers (numpy only)

A Cage holds base vertices + quads (+ optional per-corner UVs) and named vertex tags.
`subdivide` performs one Catmull-Clark step.  Vertex order after subdivision is
[original vertices | edge points | face points], so index i < n_base is the same
surface point in the coarse (LOD1) and the fine (LOD0) mesh.
"""
import numpy as np

class Cage:
    def __init__(self):
        self.v = []            # list of xyz
        self.f = []            # list of tuples (quads / tris)
        self.tags = {}         # name -> list of vertex ids
        self.ftag = []         # per face region string
        self.region = 'default'

    # ---- building
    def add(self, p):
        self.v.append(np.asarray(p, float)); return len(self.v) - 1

    def addv(self, P):
        return [self.add(p) for p in P]

    def quad(self, *ids):
        self.f.append(tuple(int(i) for i in ids)); self.ftag.append(self.region)

    def grid(self, G, closed_u=False, closed_v=False, flip=False):
        """G: 2D int array of vertex ids. -1 = hole"""
        G = np.asarray(G); R, C = G.shape
        for r in range(R if closed_u else R - 1):
            for c in range(C if closed_v else C - 1):
                a, b, d, e = G[r, c], G[(r + 1) % R, c], G[(r + 1) % R, (c + 1) % C], G[r, (c + 1) % C]
                if min(a, b, d, e) < 0: continue
                self.quad(*((a, e, d, b) if flip else (a, b, d, e)))

    def rings(self, loops, closed=True, flip=False):
        """bridge successive vertex-id loops of identical length"""
        self.grid(np.array(loops), closed_v=closed, flip=flip)

    def tag(self, name, ids):
        self.tags.setdefault(name, []).extend(int(i) for i in np.ravel(ids))

    def cap_fan(self, loop, p, flip=False):
        c = self.add(p); n = len(loop)
        for i in range(n):
            a, b = loop[i], loop[(i + 1) % n]
            self.quad(*((a, c, b) if flip else (a, b, c)))
        return c

    def cap_grid(self, loop, flip=False, sag=None):
        """close an even loop with a quad strip grid (loop of 2(a+b) verts); used for finger tips etc."""
        n = len(loop); b = max(1, n // 4); a = n // 2 - b
        P = np.array([self.v[i] for i in loop])
        # loop order: a edges, b edges, a edges, b edges
        top = [loop[i] for i in range(0, a + 1)]
        right = [loop[a + i] for i in range(0, b + 1)]
        bot = [loop[(a + b + i)] for i in range(0, a + 1)][::-1]
        left = [loop[(2 * a + b + i) % n] for i in range(0, b + 1)][::-1]
        G = -np.ones((b + 1, a + 1), int)
        G[0] = top; G[-1] = bot; G[:, 0] = left; G[:, -1] = right
        V = lambda i: np.asarray(self.v[i])
        for r in range(1, b):
            for c in range(1, a):
                s, t = c / a, r / b
                p = (1 - t) * V(top[c]) + t * V(bot[c]) + (1 - s) * V(left[r]) + s * V(right[r]) - ((1 - s) * (1 - t) * V(top[0]) + s * (1 - t) * V(top[-1]) + (1 - s) * t * V(bot[0]) + s * t * V(bot[-1]))
                G[r, c] = self.add(p if sag is None else p + sag)
        self.grid(G, flip=flip)
        return G

    # ---- arrays
    def arrays(self):
        return np.array(self.v, float), [tuple(q) for q in self.f]

    def merge(self, other, prefix=''):
        o = len(self.v)
        self.v.extend([np.asarray(p, float) for p in other.v])
        self.f.extend([tuple(i + o for i in q) for q in other.f]); self.ftag.extend(other.ftag)
        for k, ids in other.tags.items():
            self.tags.setdefault(prefix + k, []).extend([i + o for i in ids])
        return o

    def compact(self):
        """drop unreferenced vertices"""
        used = np.zeros(len(self.v), bool)
        for q in self.f: used[list(q)] = True
        m = -np.ones(len(self.v), int); m[used] = np.arange(used.sum())
        self.v = [p for p, u in zip(self.v, used) if u]
        self.f = [tuple(int(m[i]) for i in q) for q in self.f]
        self.tags = {k: [int(m[i]) for i in ids if m[i] >= 0] for k, ids in self.tags.items()}
        return m

def mirror_x(cage, eps=1e-6):
    """mirror a half cage (x>=0) across x=0, welding the centre line.
    returns new Cage and the vertex mirror map. Tags get suffix _l (x>0) / _r (x<0); centre tags stay unsuffixed + both."""
    out = Cage(); n = len(cage.v)
    V = np.array(cage.v); cen = np.abs(V[:, 0]) < eps
    out.v = [p.copy() for p in V]
    m = np.arange(n)
    for i in range(n):
        if not cen[i]:
            p = V[i].copy(); p[0] = -p[0]; m[i] = out.add(p)
        else:
            out.v[i][0] = 0.0
    out.f = [tuple(q) for q in cage.f] + [tuple(int(m[i]) for i in q)[::-1] for q in cage.f]
    out.ftag = list(cage.ftag) + list(cage.ftag)
    for k, ids in cage.tags.items():
        out.tags[k + '_l'] = list(ids); out.tags[k + '_r'] = [int(m[i]) for i in ids]
    mm = np.arange(len(out.v)); mm[:n] = m; mm[m] = np.arange(n)
    out.mirror = mm
    return out

# ------------------------------------------------------------------ Catmull-Clark

def topology(faces, nv):
    edges = {}; ef = []
    fe = []
    for fi, q in enumerate(faces):
        row = []
        for a, b in zip(q, q[1:] + q[:1]):
            k = (a, b) if a < b else (b, a)
            e = edges.get(k)
            if e is None:
                e = len(ef); edges[k] = e; ef.append([])
            ef[e].append(fi); row.append(e)
        fe.append(row)
    ev = np.array(list(edges.keys()))
    return ev, ef, fe

def subdivide(V, faces, uv=None, crease=None, linear=False):
    """one Catmull-Clark step. V (n,k) any attributes (positions, weights, deltas ...).
    uv: list per face of per-corner uv arrays.  crease: set of (a,b) sorted vertex pairs treated as sharp.
    returns V2, faces2, uv2, (ev, faceparent)"""
    V = np.asarray(V, float); n = len(V); ev, ef, fe = topology(faces, n)
    ne, nf = len(ev), len(faces); k = V.shape[1]
    fp = np.array([V[list(q)].mean(0) for q in faces])
    mid = 0.5 * (V[ev[:, 0]] + V[ev[:, 1]])
    nface = np.array([len(x) for x in ef]); bnd = nface != 2
    if crease:
        cr = np.array([(int(a), int(b)) in crease for a, b in ev]); bnd = bnd | cr
    ep = mid.copy()
    if not linear:
        fs = np.zeros((ne, k))
        for e in range(ne):
            if not bnd[e]: fs[e] = fp[ef[e][0]] + fp[ef[e][1]]
        ep[~bnd] = 0.25 * (2 * mid[~bnd] + fs[~bnd])
    # vertex rule
    vp = V.copy()
    if not linear:
        val = np.zeros(n); emid = np.zeros((n, k)); fsum = np.zeros((n, k)); fcnt = np.zeros(n)
        np.add.at(val, ev[:, 0], 1); np.add.at(val, ev[:, 1], 1)
        np.add.at(emid, ev[:, 0], mid); np.add.at(emid, ev[:, 1], mid)
        for fi, q in enumerate(faces):
            for i in q: fsum[i] += fp[fi]; fcnt[i] += 1
        bval = np.zeros(n); bsum = np.zeros((n, k))
        b = np.where(bnd)[0]
        np.add.at(bval, ev[b, 0], 1); np.add.at(bval, ev[b, 1], 1)
        np.add.at(bsum, ev[b, 0], mid[b]); np.add.at(bsum, ev[b, 1], mid[b])
        inn = (bval < 2) & (fcnt > 0)
        nn = np.maximum(val, 1)[:, None]
        vp[inn] = (fsum[inn] / fcnt[inn][:, None] + 2 * emid[inn] / nn[inn] + (nn[inn] - 3) * V[inn]) / nn[inn]
        bb = bval == 2
        vp[bb] = 0.5 * V[bb] + 0.25 * bsum[bb]
    V2 = np.vstack([vp, ep, fp])
    F2 = []; U2 = [] if uv is not None else None
    for fi, q in enumerate(faces):
        m = len(q); c = n + ne + fi
        if uv is not None:
            u = np.asarray(uv[fi]); cu = u.mean(0)
        for i in range(m):
            F2.append((q[i], n + fe[fi][i], c, n + fe[fi][i - 1]))
            if uv is not None:
                U2.append(np.array([u[i], 0.5 * (u[i] + u[(i + 1) % m]), cu, 0.5 * (u[i] + u[i - 1])]))
    return V2, F2, U2, dict(edges=ev, ne=ne, nf=nf, n=n)

def subdivide_tags(tags, n, info, faces):
    """a tag containing both ends of an edge also gets the edge point; all corners of a face -> face point"""
    out = {}; ev = info['edges']; ne = info['ne']
    for k, ids in tags.items():
        s = np.zeros(n, bool); s[list(ids)] = True
        e = np.where(s[ev[:, 0]] & s[ev[:, 1]])[0]
        fi = [i for i, q in enumerate(faces) if all(s[j] for j in q)]
        out[k] = list(ids) + (n + e).tolist() + [n + ne + i for i in fi]
    return out

def adjacency(faces, n):
    nb = [set() for _ in range(n)]
    for q in faces:
        for a, b in zip(q, q[1:] + q[:1]): nb[a].add(b); nb[b].add(a)
    return nb

def lap_matrix(faces, n):
    """returns arrays for fast umbrella averaging"""
    ev, _, _ = topology(faces, n)
    deg = np.zeros(n); np.add.at(deg, ev[:, 0], 1); np.add.at(deg, ev[:, 1], 1)
    return ev, np.maximum(deg, 1)

def smooth(V, ev, deg, w=0.5, it=1, mask=None):
    """umbrella smoothing of any attribute; mask = per vertex amount 0..1"""
    V = np.array(V, float); one = V.ndim == 1
    if one: V = V[:, None]
    m = np.full((len(V), 1), w) if mask is None else (np.asarray(mask, float)[:, None] * w)
    for _ in range(it):
        s = np.zeros_like(V)
        np.add.at(s, ev[:, 0], V[ev[:, 1]]); np.add.at(s, ev[:, 1], V[ev[:, 0]])
        V += m * (s / deg[:, None] - V)
    return V[:, 0] if one else V

def vnormals(V, faces):
    N = np.zeros_like(V)
    for q in faces:
        p = V[list(q)]
        if len(q) == 4: nrm = np.cross(p[2] - p[0], p[3] - p[1])
        else: nrm = np.cross(p[1] - p[0], p[2] - p[0])
        for i in q: N[i] += nrm
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)

def face_arrays(faces):
    """(m,4) int array, triangles padded with -1"""
    return np.array([tuple(q) + (-1,) * (4 - len(q)) for q in faces], int)

def tri_count(faces):
    return int(sum(len(q) - 2 for q in faces))

def orient(C, flip_y=True):
    """make the winding consistent per connected component and outward in Blender space (sculpt space is left handed)"""
    from collections import deque
    F = [tuple(q) for q in C.f]; ed = {}
    for i, q in enumerate(F):
        for a, b in zip(q, q[1:] + q[:1]): ed.setdefault((min(a, b), max(a, b)), []).append(i)
    seen = np.zeros(len(F), bool); V = np.array(C.v) * ([1, -1, 1] if flip_y else [1, 1, 1])
    comps = []
    for s in range(len(F)):
        if seen[s]: continue
        seen[s] = True; dq = deque([s]); comp = [s]
        while dq:
            i = dq.popleft(); q = F[i]
            for a, b in zip(q, q[1:] + q[:1]):
                for j in ed[(min(a, b), max(a, b))]:
                    if seen[j]: continue
                    r = F[j]; same = any(x == a and y == b for x, y in zip(r, r[1:] + r[:1]))
                    if same: F[j] = r[::-1]
                    seen[j] = True; dq.append(j); comp.append(j)
        vol = 0.0; c0 = V[list({i for f in comp for i in F[f]})].mean(0)
        for f in comp:
            q = F[f]
            for k in range(1, len(q) - 1): vol += np.dot(V[q[0]] - c0, np.cross(V[q[k]] - c0, V[q[k + 1]] - c0))
        if vol < 0:
            for f in comp: F[f] = F[f][::-1]
        comps.append(comp)
    C.f = F; C.components = comps
    return C

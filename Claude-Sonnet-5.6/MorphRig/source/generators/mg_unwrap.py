"""Give every UV island its own texture space.

The procedural texture shaders address parts through fixed atlas rectangles (plate, strap, icon ...), and the mesh
builders emit UVs in those "semantic" rectangles, where several pieces can lie on top of each other. This module
then packs all islands of the affected materials without overlap (one uniform scale per material, no rotation;
mirrored left/right islands keep sharing) and remembers for every face how to get back to the semantic
coordinates, so the same shaders bake the textures into the new layout. LOD0 defines the layout; the other LODs
and the deployed beacon prop move their islands to the place of the matching LOD0 island."""
from collections import defaultdict

from mathutils import Vector

from mg_params import MATERIALS, TEXSIZE

UNWRAP = ("M_Armor", "M_Accent", "M_Hair")
PADDING = 5          # texels between islands


def islands(M, mat):
    """Faces of one material grouped by shared edges with identical UVs."""
    faces = [i for i, m in enumerate(M.mat) if m == mat]
    parent = {i: i for i in faces}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    edges = {}
    for i in faces:
        f, uv = M.faces[i], M.uvs[i]
        n = len(f)
        for k in range(n):
            a = (f[k], round(uv[k][0], 5), round(uv[k][1], 5))
            b = (f[(k + 1) % n], round(uv[(k + 1) % n][0], 5), round(uv[(k + 1) % n][1], 5))
            j = edges.setdefault((a, b) if a < b else (b, a), i)
            if j != i:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in faces:
        groups[find(i)].append(i)
    out = []
    for members in groups.values():
        us = [u for i in members for u, _ in M.uvs[i]]
        vs = [v for i in members for _, v in M.uvs[i]]
        points = [M.co[v] for i in members for v in M.faces[i]]
        centre = sum(points, Vector()) / len(points)
        out.append(dict(faces=members, lo=(min(us), min(vs)), hi=(max(us), max(vs)), centre=tuple(centre),
                        part=M.part[members[0]]))
    return out


def _mirrored(a, b):
    """Left/right twins that already share their atlas rectangle."""
    ca, cb = a["centre"], b["centre"]
    same_rect = all(abs(a[key][k] - b[key][k]) < 0.004 for key in ("lo", "hi") for k in (0, 1))
    return (a["part"] == b["part"] and same_rect and abs(ca[0]) > 0.012 and abs(ca[0] + cb[0]) < 0.012
            and abs(ca[1] - cb[1]) < 0.012 and abs(ca[2] - cb[2]) < 0.012)


def _shelves(sizes, scale, pad):
    """Positions for rectangles (already sorted by height), or None if they do not fit the unit square."""
    x = y = pad
    row = 0.0
    out = []
    for w, h in sizes:
        w, h = w * scale, h * scale
        if x + w + pad > 1.0:
            x, y, row = pad, y + row + pad, 0.0
        if x + w + pad > 1.0 or y + h + pad > 1.0:
            return None
        out.append((x, y))
        x += w + pad
        row = max(row, h)
    return out


def layout(M):
    """Pack the islands of LOD0 and move them there. Returns a JSON-serialisable layout."""
    result = {}
    for name in UNWRAP:
        mat = MATERIALS.index(name)
        groups = []
        for island in islands(M, mat):
            for group in groups:
                if len(group) == 1 and _mirrored(group[0], island):
                    group.append(island)
                    break
            else:
                groups.append([island])
        size = TEXSIZE[name]
        pad = PADDING / size

        def extent(group):
            a = group[0]
            return (max(a["hi"][0] - a["lo"][0], 2.0 / size), max(a["hi"][1] - a["lo"][1], 2.0 / size))

        groups.sort(key=lambda g: (-extent(g)[1], -extent(g)[0], g[0]["centre"]))
        sizes = [extent(g) for g in groups]
        low, high = 0.05, 3.0
        for _ in range(30):
            middle = (low + high) / 2
            if _shelves(sizes, middle, pad):
                low = middle
            else:
                high = middle
        positions = _shelves(sizes, low, pad)
        result[name] = [dict(part=g[0]["part"], lo=g[0]["lo"], hi=g[0]["hi"], centres=[i["centre"] for i in g],
                             scale=low, pos=positions[k]) for k, g in enumerate(groups)]
    apply(M, result)
    return result


def apply(M, placements):
    """Move every island of M to the place of its LOD0 counterpart and note the way back in M.sem."""
    M.sem = getattr(M, "sem", {})
    for name, records in placements.items():
        mat = MATERIALS.index(name)
        for island in islands(M, mat):
            def cost(record):
                distance = min((Vector(island["centre"]) - Vector(c)).length for c in record["centres"])
                bounds = sum(abs(island["lo"][k] - record["lo"][k]) + abs(island["hi"][k] - record["hi"][k]) for k in (0, 1))
                apart = any(island["lo"][k] > record["hi"][k] or island["hi"][k] < record["lo"][k] for k in (0, 1))
                return distance + 0.6 * bounds + (10.0 if apart else 0.0) + (0.0 if record["part"] == island["part"] else 1.0)

            best = min(records, key=cost)
            lo, pos, scale = best["lo"], best["pos"], best["scale"]
            for i in island["faces"]:
                M.uvs[i] = [(pos[0] + (u - lo[0]) * scale, pos[1] + (v - lo[1]) * scale) for u, v in M.uvs[i]]
                M.sem[i] = (lo[0], lo[1], scale, pos[0], pos[1])

"""Numpy-generated capsule mesh."""
import numpy as np
from mathutils import Vector, Matrix


def build_capsule(radius, half_length, radial=16, caps=8):
    """Returns (verts, tris) for a capsule along local +Z.

    half_length: half of the cylinder section length (excluding caps).
    """
    verts = []
    faces = []
    n_rings = radial

    # bottom pole
    bottom_pole = 0
    verts.append((0.0, 0.0, -half_length - radius))

    # bottom hemisphere rings (pole -> equator)
    bottom_ring_start = len(verts)
    for i in range(1, caps + 1):
        alpha = (i / caps) * (np.pi / 2.0)
        z = -half_length - radius * np.cos(alpha)
        rr = radius * np.sin(alpha)
        for j in range(n_rings):
            phi = (j / n_rings) * 2 * np.pi
            verts.append((rr * np.cos(phi), rr * np.sin(phi), z))
    # bottom equator ring = last ring (i=caps: alpha=pi/2, z=-half_length, rr=radius)

    # top hemisphere rings (equator -> pole): i=1 is equator side, i=caps near pole
    top_ring_start = len(verts)
    for i in range(1, caps + 1):
        alpha = (i / caps) * (np.pi / 2.0)
        z = half_length + radius * np.cos(alpha)
        rr = radius * np.sin(alpha)
        # hmm: at i=1, alpha small => z~+L+r, rr~small (near pole)
        # We want i=1 to be the equator side, i=caps the pole side.
        # Flip: use (1 - i/caps): alpha near pi/2 at i=1 (equator), near 0 at i=caps (pole)
        alpha2 = (1.0 - i / caps) * (np.pi / 2.0)
        z = half_length + radius * np.cos(alpha2)
        rr = radius * np.sin(alpha2)
        for j in range(n_rings):
            phi = (j / n_rings) * 2 * np.pi
            verts.append((rr * np.cos(phi), rr * np.sin(phi), z))

    # bottom pole fan
    for j in range(n_rings):
        j1 = (j + 1) % n_rings
        faces.append((bottom_pole, bottom_ring_start + j1, bottom_ring_start + j))

    # cylinder faces (bottom equator at bottom_ring_start + (caps-1)*n_rings)
    bottom_eq = bottom_ring_start + (caps - 1) * n_rings
    top_eq = top_ring_start + 0  # i=1 ring is equator side
    for j in range(n_rings):
        j1 = (j + 1) % n_rings
        faces.append((bottom_eq + j, top_eq + j, top_eq + j1, bottom_eq + j1))

    # bottom hemisphere faces: pole fan done above; between rings
    for i in range(caps - 1):
        ring_a = bottom_ring_start + i * n_rings
        ring_b = bottom_ring_start + (i + 1) * n_rings
        for j in range(n_rings):
            j1 = (j + 1) % n_rings
            faces.append((ring_a + j, ring_b + j, ring_b + j1, ring_a + j1))

    # top hemisphere faces: between rings
    for i in range(caps - 1):
        ring_a = top_ring_start + i * n_rings
        ring_b = top_ring_start + (i + 1) * n_rings
        for j in range(n_rings):
            j1 = (j + 1) % n_rings
            faces.append((ring_a + j, ring_b + j, ring_b + j1, ring_a + j1))

    # top pole fan
    top_pole = len(verts)
    verts.append((0.0, 0.0, half_length + radius))
    last_ring = top_ring_start + (caps - 1) * n_rings
    for j in range(n_rings):
        j1 = (j + 1) % n_rings
        faces.append((last_ring + j, top_pole, last_ring + j1))

    # triangulate quads
    tris = []
    for f in faces:
        if len(f) == 3:
            tris.append(f)
        elif len(f) == 4:
            tris.append((f[0], f[1], f[2]))
            tris.append((f[0], f[2], f[3]))

    # orient each face outward: normal dot (centroid - axis_line) > 0
    V = np.array(verts, dtype=float)
    out = []
    for (a, b, c) in tris:
        p0, p1, p2 = V[a], V[b], V[c]
        n = np.cross(p1 - p0, p2 - p0)
        centroid = (p0 + p1 + p2) / 3.0
        d = centroid.dot(n)
        if d < 0:
            out.append((a, c, b))
        else:
            out.append((a, b, c))
    return verts, out


def capsule_mesh_from_points(p0, p1, radius, radial=16, caps=8):
    import bpy

    v = p1 - p0
    length = v.length
    if length < 1e-4:
        length = 1e-4
    half_length = max(length / 2.0 - radius, 0.001)

    verts, tris = build_capsule(radius, half_length, radial=radial, caps=caps)

    mesh = bpy.data.meshes.new("capsule")
    mesh.from_pydata(verts, [], tris)
    mesh.update()

    direction = v.normalized()
    mid = (p0 + p1) * 0.5
    z_axis = Vector((0, 0, 1))
    axis = z_axis.cross(direction)
    angle = z_axis.angle(direction)

    obj = bpy.data.objects.new("capsule", mesh)
    bpy.context.scene.collection.objects.link(obj)
    if axis.length > 1e-6 and angle > 1e-6:
        obj.rotation_euler = Matrix.Rotation(angle, 4, axis.normalized()).to_euler("XYZ")
    obj.location = mid
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

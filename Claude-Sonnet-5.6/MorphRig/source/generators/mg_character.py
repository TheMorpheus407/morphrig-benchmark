"""Assemble the complete Operative mesh for one level of detail."""
from mg_params import LODS
import mg_meshlib
import mg_body
import mg_head
import mg_hair
import mg_gear


def build_mesh(lod):
    cfg = LODS[lod]
    M = mg_meshlib.Mesh()
    rings = mg_body.build_body(M, cfg)
    neck = [M.co[i].copy() for i in rings[-1]]
    info = mg_head.build_head(M, cfg, neck)
    mg_meshlib.weld(M, 2e-6)          # joins neck to torso and the back seam of the head
    mg_hair.build_hair(M, cfg)
    mg_gear.build_gear(M, cfg)
    mg_meshlib.compact(M)
    return M, info

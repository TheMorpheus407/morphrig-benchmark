"""Single entry point that assembles the whole character geometry.

Every consumer (geometry/UV audits, the texture painter, the Blender assembly
and the FBX exporter) builds the character through build() so that they all
see the same vertices, weights, UVs and material assignment.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

#: islands whose UV stacking is part of the published layout
UV_ALLOW = ("eyeball",)


def build(detail=1.0, deoverlap=True):
    """Body + hands + head + outfit at the given detail level (1.0 / 0.5 / 0.25)."""
    from meshlib import Geo, deoverlap as _deoverlap
    import body
    import hands
    import head
    import outfit
    geo = Geo()
    body.build_body(geo, detail)
    hands.build_hands(geo, detail)
    head.build_head(geo, detail)
    outfit.build_outfit(geo, detail)
    if deoverlap:
        _deoverlap(geo, allow=UV_ALLOW)
    return geo

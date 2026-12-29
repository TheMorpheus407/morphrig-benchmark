"""MORPHRIG - registry of all 96 named clips / poses."""
import importlib
MODULES = ['mr_clips_loco', 'mr_clips_move', 'mr_clips_combat', 'mr_clips_react', 'mr_clips_social', 'mr_clips_dialogue']
def register_all():
    from mr_anim import CLIPS
    if CLIPS: return CLIPS
    for m in MODULES:
        try: importlib.import_module(m).register()
        except ModuleNotFoundError as e:
            if m not in str(e): raise
    return CLIPS

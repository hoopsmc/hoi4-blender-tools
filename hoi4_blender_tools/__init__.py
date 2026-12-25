"""HOI4 Blender Tools. The portable modules do not import Blender."""
__version__ = "0.1.0"


def register():
    from .ui import register as enable
    enable()


def unregister():
    from .ui import unregister as disable
    disable()

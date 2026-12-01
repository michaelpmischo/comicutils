import tkinter
__root = tkinter.Tk()
__labl = tkinter.Label()
DEFAULT_BG_COLOR = (f"#"
            f"{__labl.winfo_rgb(__labl.cget('bg'))[0] // 256:02x}"
            f"{__labl.winfo_rgb(__labl.cget('bg'))[1] // 256:02x}"
            f"{__labl.winfo_rgb(__labl.cget('bg'))[2] // 256:02x}")
DEFAULT_FG_COLOR = (f"#"
            f"{__labl.winfo_rgb(__labl.cget('fg'))[0] // 256:02x}"
            f"{__labl.winfo_rgb(__labl.cget('fg'))[1] // 256:02x}"
            f"{__labl.winfo_rgb(__labl.cget('fg'))[2] // 256:02x}")
__labl.destroy()
__root.destroy()
DEFAULT_DISABLED_COLOR = "#555555"
DEFAULT_SELECTED_COLOR = "#FFFFC5"

from .autoscrollbar import AutoScrollbar
from .callbackmanager import CallbackManager
from .bindmanager import BindEventManager
from .gifplayer import AnimatedDrawer, AnimatedLabelDrawer, AnimatedCanvasDrawer
from .menubars import ViewerContextMenu, ViewerMenu
from .popups import Tooltip, PopupWindow, ProgressBar, OptionsDialog
from .toolbars import ViewController, LayoutController, ComicController, ViewerToolBar
from .navigationframe import NavigationFrame
from .readframe import ReadFrame, VERTICAL_SCROLL, HORIZONTAL_SCROLL, DOUBLE_PAGES, SINGLE_PAGES, ORIENTATIONS
from .canvasframe import CanvasReadFrame
from .webframe import WebReadFrame
from .viewer import ComicViewer

__all__ = [
    'AutoScrollbar',
    'CallbackManager',
    'BindEventManager',
    'AnimatedDrawer',
    'AnimatedLabelDrawer',
    'AnimatedCanvasDrawer',
    'ViewerContextMenu',
    'ViewerMenu',
    'Tooltip',
    'PopupWindow',
    'ProgressBar',
    'OptionsDialog',
    'ViewController',
    'LayoutController',
    'ComicController',
    'ViewerToolBar',
    'NavigationFrame',
    'ReadFrame',
    'VERTICAL_SCROLL',
    'HORIZONTAL_SCROLL',
    'DOUBLE_PAGES',
    'SINGLE_PAGES',
    'ORIENTATIONS',
    'CanvasReadFrame',
    'WebReadFrame',
    'ComicViewer',
    'DEFAULT_BG_COLOR',
    'DEFAULT_FG_COLOR',
    'DEFAULT_SELECTED_COLOR',
    'DEFAULT_DISABLED_COLOR',
]
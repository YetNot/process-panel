"""Serve the Panel page like `panel web`, but without opening a browser: for checks by agents."""

import sys

from process_panel.psutil_system import PsutilSystem
from process_panel.service import PanelService
from process_panel.web import serve

sys.exit(serve(PanelService(PsutilSystem()), open_browser=False))

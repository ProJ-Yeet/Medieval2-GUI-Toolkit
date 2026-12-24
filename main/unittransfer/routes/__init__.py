"""The addresses the server answers, one module per area of the toolkit.

Each module holds one class: its routes first (see :mod:`.table` for how one is
written), then the helpers they call. ``server.Handler`` is all of them together,
so ``self`` is the request everywhere and ``self.registry`` the mods. To add a
route, put a marked method in the module of its area; ``docs/API.md`` is written
from them (``python -m unittransfer.routes.apidoc``).
"""
from .armory import ArmoryRoutes
from .art import ArtRoutes
from .buildings import BuildingsRoutes
from .campaign import CampaignRoutes
from .factions import FactionsRoutes
from .maps import MapsRoutes
from .models import ModelsRoutes
from .mods import ModsRoutes
from .pages import PagesRoutes
from .system import SystemRoutes
from .textfiles import TextfilesRoutes
from .transfers import TransfersRoutes
from .units import UnitsRoutes
from .table import Table

ALL = (PagesRoutes, SystemRoutes, ModsRoutes,
       UnitsRoutes, TransfersRoutes, ModelsRoutes, ArmoryRoutes, ArtRoutes,
       FactionsRoutes, TextfilesRoutes, CampaignRoutes, MapsRoutes, BuildingsRoutes)
ROUTES = Table(ALL)

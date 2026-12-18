"""Central registry of GMT Studio production modules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PyQt6.QtWidgets import QWidget


@dataclass(frozen=True)
class ModuleDefinition:
    """Metadata and lazy factory for a GMT Studio module."""

    id: str
    title: str
    subtitle: str
    description: str
    status: str  # "active" | "coming_soon"
    badge: str
    factory: Optional[Callable[[], QWidget]] = None


def _create_synthe_view() -> QWidget:
    from ui.synthe_view import SyntheView

    return SyntheView()


def _create_photo_frame_view() -> QWidget:
    from ui.photo_frame_view import PhotoFrameView

    return PhotoFrameView()


def _create_photo_retouch_view() -> QWidget:
    from ui.photo_retouch_view import PhotoRetouchView

    return PhotoRetouchView()


def get_modules() -> list[ModuleDefinition]:
    """Return the ordered list of modules displayed on the Home hub."""
    return [
        ModuleDefinition(
            id="synthe",
            title="Générateur de Synthés TV",
            subtitle="Bandeaux & Lower-Thirds 16:9",
            description=(
                "Création de bandeaux et synthés 16:9 transparents (.PNG) "
                "pour le montage et le direct."
            ),
            status="active",
            badge="ACTIF",
            factory=_create_synthe_view,
        ),
        ModuleDefinition(
            id="photo_frame",
            title="Habillage Photo Invités",
            subtitle="Cadres PNG • VôVô, Canapé Rouge & Interview Exclusive",
            description=(
                "Placez la photo d'un invité derrière un cadre PNG transparent "
                "(VôVô, Canapé Rouge, Interview Exclusive...), ajustez le cadrage et exportez."
            ),
            status="active",
            badge="ACTIF",
            factory=_create_photo_frame_view,
        ),
        ModuleDefinition(
            id="photo_retouch",
            title="Retouche Photo Pro",
            subtitle="Studio GMT • Portrait & Reportage 100 % Local",
            description=(
                "Retouche photo professionnelle hors ligne : balance des blancs, "
                "visage éclairé sans brûler les blancs, lissage peau naturel et netteté précise."
            ),
            status="active",
            badge="ACTIF",
            factory=_create_photo_retouch_view,
        ),
    ]

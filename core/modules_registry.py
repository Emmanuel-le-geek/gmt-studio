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
            id="module_3",
            title="Module 3 (En développement)",
            subtitle="Emplacement réservé",
            description=(
                "Emplacement prêt pour intégrer un futur module éditorial ou "
                "d'automatisation audiovisuelle Gabon Media Time."
            ),
            status="coming_soon",
            badge="Prochainement",
            factory=None,
        ),
    ]

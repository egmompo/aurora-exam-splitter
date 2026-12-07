"""The user-drawn "name zone" for the assign-students screen.

Pure geometry, no I/O. The user drags a rectangle over one exam's header
crop to mark where students write their name (it comes pre-drawn from
the names read); every exam card then shows just that area, enlarged.
Coordinates are fractions (0..1) of the WHOLE page -- x across its width,
y down its height -- so they're independent of render DPI, page size,
on-screen card width and of how tall the header crop is (it grows to fit
the zone: a surnames field below the default crop was cut off, 2026-11-06).
"""

from dataclasses import dataclass

HEADER_FRACTION = 0.25
"""Default (and minimum) top share of the page shown as the assign screen's
header crop. Chosen on the first sample templates (name at 14-23% of the
page); the crop grows past it to fit the name zone, or on request ("Mostrar
más cabecera"), up to MAX_HEADER_FRACTION. Separate from the OCR
detector's own crop on purpose -- see web/rutas/asignacion.py's encabezado() docstring."""

MAX_HEADER_FRACTION = 0.6
"""Tallest header crop the assign screen may ask for."""

MARGIN_X = 0.02
MARGIN_Y = 0.01
"""Safety margin added around the drawn zone, as fractions of the page's
width/height (~4mm / ~3mm on A4): scans shift a few millimetres between
pages, so a tight rectangle drawn on one exam could clip the name on
another."""

MIN_WIDTH = 0.02
MIN_HEIGHT = 0.005
"""Smallest accepted zone, as page fractions (~4 mm x ~1.5 mm on A4) --
rejects accidental clicks that register as a near-zero-size drag."""

BLANK_INK_FRACTION = 0.001
"""Below this share of dark pixels, the zone counts as blank and the UI
falls back to the full header for that exam. Deliberately conservative,
measured on the 43 real sample exams (2026-10-27): the faintest real
handwritten name was 0.0026 and stray marks in genuinely empty areas
reached 0.0025 -- ink amount alone can't separate those, so this only
catches zones that are practically empty, never hiding a real name. A name
written elsewhere with an arrow crossing the zone is NOT caught (~0.005);
the per-exam toggle covers that case."""


@dataclass(frozen=True)
class NameZone:
    """Fractions (0..1) of the page: x across its width, y down its height."""

    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def parse(cls, texto: str) -> "NameZone":
        """Parses "x0,y0,x1,y1"; raises ValueError on anything invalid."""
        partes = texto.split(",")
        if len(partes) != 4:
            raise ValueError("La zona debe tener cuatro valores: x0,y0,x1,y1.")
        try:
            x0, y0, x1, y1 = (float(p) for p in partes)
        except ValueError:
            raise ValueError("La zona contiene valores no numéricos.") from None
        if not all(0.0 <= v <= 1.0 for v in (x0, y0, x1, y1)):
            raise ValueError("Los valores de la zona deben estar entre 0 y 1.")
        if x1 - x0 < MIN_WIDTH or y1 - y0 < MIN_HEIGHT:
            raise ValueError("La zona es demasiado pequeña.")
        return cls(x0, y0, x1, y1)

    def page_rect(self, *, with_margin: bool) -> tuple[float, float, float, float]:
        """This zone, optionally expanded by the safety margin (clamped to
        the page). The margin is for what's shown; the blank check uses the
        exact drawn zone, so the margin can't pull in the edge of the
        printed "NOMBRE Y APELLIDOS:" label and make every exam look
        non-blank."""
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        if with_margin:
            x0, x1 = x0 - MARGIN_X, x1 + MARGIN_X
            y0, y1 = y0 - MARGIN_Y, y1 + MARGIN_Y
        return (max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1))

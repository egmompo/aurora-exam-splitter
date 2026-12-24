"""Thin wrapper around the combined exam PDF: page access, rendering, extraction."""

from collections.abc import Callable, Hashable
from typing import TypeVar

import pymupdf

T = TypeVar("T")

CONTRAST_RANGE = 90
"""contrast_image() stretches at most this many grey levels (below the
paper's white) to the full range: about 3x."""


def join_pdfs(paths, dest) -> list[int]:
    """Joins several scanned PDFs, in the given order, into one at `dest`:
    one stack of exams scanned as several sub-stacks, continuous across
    files (an exam may start in one and end in the next). Returns each
    file's first page (0-indexed) in the joined PDF. Page rotations are
    kept as each file has them."""
    unido = pymupdf.open()
    inicios = []
    try:
        for ruta in paths:
            inicios.append(len(unido))
            with pymupdf.open(ruta) as parte:
                unido.insert_pdf(parte)
        unido.save(dest)
    finally:
        unido.close()
    return inicios


class PdfSource:
    def __init__(self, path, memory: dict | None = None):
        """`memory`: what's been read of this very PDF before (recall);
        None: nothing is remembered."""
        self._doc = pymupdf.open(path)
        self._memory = memory
        self._scanned = list(range(len(self._doc)))  # each page's place in the file, before any swap
        self._turned: set[int] = set()
        self._swapped: list[int] = []

    @property
    def page_count(self) -> int:
        return len(self._doc)

    def recall(self, what: Hashable, page_index: int, compute: Callable[[], T]) -> T:
        """`compute()`, something slow worked out from one page's image
        alone, or its result if this PDF's memory has it: by the page as
        scanned and which way up it is now, so turning or swapping pages
        never gives another's. `what` names it, with whatever else it
        depends on. The result is shared: not to be modified."""
        if self._memory is None:
            return compute()
        clave = (what, self._scanned[page_index], page_index in self._turned)
        if clave not in self._memory:
            self._memory[clave] = compute()
        return self._memory[clave]

    def bytes_per_page(self) -> float:
        """The file's size over its pages: what a page adds to an exported
        PDF, roughly (scans are images of about the same size), for the
        Exportar screen's estimate."""
        import os

        return os.path.getsize(self._doc.name) / max(1, len(self._doc))

    def turn_upside_down(self, page_index: int) -> None:
        """Turns a page scanned upside down by 180 degrees, in this in-memory
        copy only (the uploaded file is untouched): its rotation is what
        every rendering and extract_range() go by, so from here on the page
        reads the right way up everywhere -- OCR, thumbnails, crops,
        darkness, and the student's exported PDF."""
        page = self._doc[page_index]
        page.set_rotation((page.rotation + 180) % 360)
        self._turned ^= {page_index}

    @property
    def turned_pages(self) -> list[int]:
        """Pages turned by turn_upside_down(), in order."""
        return sorted(self._turned)

    def swap_with_next(self, page_index: int) -> None:
        """Swaps a page with the next one, in this in-memory copy only (the
        uploaded file is untouched): a sheet scanned back first (a
        statement fed face-down puts its cover on the even page). From here
        on every rendering, measure and extract_range() sees the two pages
        in the right order."""
        self._doc.move_page(page_index + 1, page_index)
        self._turned = {page_index + 1 if p == page_index else page_index if p == page_index + 1 else p
                        for p in self._turned}
        self._swapped.append(page_index)
        i = page_index
        self._scanned[i], self._scanned[i + 1] = self._scanned[i + 1], self._scanned[i]

    @property
    def swapped_sheets(self) -> list[int]:
        """The first page of each pair swapped by swap_with_next(), in order."""
        return sorted(self._swapped)

    def page_gray(self, page_index: int, *, dpi: int):
        """A whole page, grey, as a numpy array (height x width): its look
        (core/cover_look.py)."""
        import numpy as np

        pix = self._doc[page_index].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.stride)[:, : pix.w].copy()

    def bottom_band_gray(self, page_index: int, *, height_fraction: float, dpi: int):
        """The bottom `height_fraction` of a page, grey, as a numpy array --
        a page scanned upside down has its top there (boundary_detector)."""
        import numpy as np

        page = self._doc[page_index]
        r = page.rect
        clip = pymupdf.Rect(0, r.height * (1 - height_fraction), r.width, r.height)
        pix = page.get_pixmap(clip=clip, dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.stride)[:, : pix.w].copy()

    def header_image(self, page_index: int, *, height_fraction: float = 0.20, dpi: int = 150) -> bytes:
        """PNG bytes of the top `height_fraction` of a page (for OCR)."""
        page = self._doc[page_index]
        rect = pymupdf.Rect(0, 0, page.rect.width, page.rect.height * height_fraction)
        pix = page.get_pixmap(clip=rect, dpi=dpi)
        return pix.tobytes("png")

    def header_pixels(self, page_index: int, *, height_fraction: float, dpi: int):
        """The top `height_fraction` of a page as an RGB numpy array
        (height x width x 3) -- for OCR fed raw pixels instead of a PNG."""
        import numpy as np

        page = self._doc[page_index]
        rect = pymupdf.Rect(0, 0, page.rect.width, page.rect.height * height_fraction)
        pix = page.get_pixmap(clip=rect, dpi=dpi, alpha=False)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].copy()

    def page_size(self, page_index: int) -> tuple[float, float]:
        """(width, height) in PDF points."""
        rect = self._doc[page_index].rect
        return (rect.width, rect.height)

    def _clip(self, page_index: int, rect: tuple[float, float, float, float]):
        """`rect` is (x0, y0, x1, y1) as fractions (0..1) of the page."""
        page = self._doc[page_index]
        w, h = page.rect.width, page.rect.height
        return page, pymupdf.Rect(rect[0] * w, rect[1] * h, rect[2] * w, rect[3] * h)

    def region_image(self, page_index: int, rect: tuple[float, float, float, float], *, dpi: int = 200) -> bytes:
        """PNG bytes of an arbitrary page area, `rect` as page fractions."""
        page, clip = self._clip(page_index, rect)
        return page.get_pixmap(clip=clip, dpi=dpi).tobytes("png")

    def ink_fraction(
        self, page_index: int, rect: tuple[float, float, float, float], *, dpi: int = 60, threshold: int = 160
    ) -> float:
        """Share (0..1) of pixels darker than `threshold` (0-255 grayscale)
        in a page area -- a cheap "is anything written here" measure. 160
        rather than a lighter cut-off: lighter ones also counted faint
        printed elements and scan noise as ink (measured on the samples)."""
        page, clip = self._clip(page_index, rect)
        pix = page.get_pixmap(clip=clip, dpi=dpi, colorspace=pymupdf.csGRAY)
        muestras = pix.samples
        if not muestras:
            return 0.0
        return sum(1 for b in muestras if b < threshold) / len(muestras)

    def horizontal_ink_extent(
        self,
        page_index: int,
        rect: tuple[float, float, float, float],
        *,
        dpi: int = 40,
        threshold: int = 160,
        min_dark_pixels: int = 2,
    ) -> tuple[float, float] | None:
        """Leftmost/rightmost x (page fractions) of any ink inside `rect`, or
        None if it's blank. A column counts only with at least
        `min_dark_pixels` dark pixels, so a single speck of scan dust in the
        margin doesn't widen it (measured on the samples: 1 vs 2 changed
        the result, 2 vs 3 didn't)."""
        page, clip = self._clip(page_index, rect)
        pix = page.get_pixmap(clip=clip, dpi=dpi, colorspace=pymupdf.csGRAY)
        ancho, alto, muestras, paso = pix.width, pix.height, pix.samples, pix.stride
        def oscuros(c: int) -> int:
            return sum(1 for f in range(alto) if muestras[f * paso + c] < threshold)

        columnas = [c for c in range(ancho) if oscuros(c) >= min_dark_pixels]
        if not columnas:
            return None
        ancho_rect = rect[2] - rect[0]
        return (rect[0] + ancho_rect * columnas[0] / ancho, rect[0] + ancho_rect * (columnas[-1] + 1) / ancho)

    def thumbnail(self, page_index: int, *, dpi: int = 80) -> bytes:
        """PNG bytes of a full page, at a resolution suitable for a UI thumbnail."""
        page = self._doc[page_index]
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png")

    def extract_range(self, start_page: int, end_page: int, skip: set[int] | frozenset[int] = frozenset()) -> bytes:
        """PDF bytes for 0-indexed pages [start_page, end_page), minus the
        pages in `skip` (blank pages left out, core/blank_pages.py)."""
        return self.extract_pages(range(start_page, end_page), skip)

    def extract_pages(self, pages, skip: set[int] | frozenset[int] = frozenset()) -> bytes:
        """PDF bytes for these 0-indexed pages, in this order (one problem's
        pages need not be together), minus those in `skip`."""
        nuevo = pymupdf.open()
        paginas = [p for p in pages if p not in skip]
        # Consecutive runs in one insert each: one insert per page is slower
        # and repeats shared resources.
        tramo_inicio = None
        for k, p in enumerate(paginas):
            if tramo_inicio is None:
                tramo_inicio = p
            if k + 1 == len(paginas) or paginas[k + 1] != p + 1:
                nuevo.insert_pdf(self._doc, from_page=tramo_inicio, to_page=p)
                tramo_inicio = None
        data = nuevo.tobytes()
        nuevo.close()
        return data

    def darkness(self, page_index: int):
        """The page's darkness array for core/blank_pages.py: its inner area
        (EDGE off each side) at blank_pages.DPI."""
        import numpy as np

        from .blank_pages import DPI, EDGE, darkness

        r = self._doc[page_index].rect
        clip = pymupdf.Rect(r.width * EDGE, r.height * EDGE, r.width * (1 - EDGE), r.height * (1 - EDGE))
        pix = self._doc[page_index].get_pixmap(clip=clip, dpi=DPI, alpha=False, colorspace=pymupdf.csRGB)
        return darkness(np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3))

    def contrast_image(self, page_index: int, *, dpi: int = 80) -> bytes:
        """PNG of a whole page, in colour, with its contrast stretched, so
        faint marks (pencil, a short note) show: at thumbnail size a page
        with a faint pencil answer otherwise looks exactly like a blank
        one. The stretch is measured on the grey and applied alike to every
        channel: the paper stays white, the print keeps its colours (a
        logo, a picture: a statement page is easier to recognise)."""
        import numpy as np

        pix = self._doc[page_index].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.stride)[:, : pix.w * 3]
        rgb = rgb.reshape(pix.h, pix.w, 3).astype(np.float32)
        g = rgb.mean(axis=2)
        # White point: the paper. Dark point: the page's darkest ink, but no
        # closer to white than CONTRAST_RANGE -- on a nearly white page the
        # darkest pixel is paper grain, and stretching that to black turned
        # every blank page into grey static. Capped, faint pencil (40+ levels
        # below white) still comes out clearly dark.
        claro = float(np.percentile(g, 99))
        oscuro = min(float(np.percentile(g, 0.5)), claro - CONTRAST_RANGE)
        rgb = np.clip((rgb - oscuro) * 255 / max(claro - oscuro, 1.0), 0, 255)
        estirada = pymupdf.Pixmap(pymupdf.csRGB, pix.w, pix.h, rgb.astype(np.uint8).tobytes(), False)
        return estirada.tobytes("png")

    def close(self) -> None:
        self._doc.close()

    def __enter__(self) -> "PdfSource":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

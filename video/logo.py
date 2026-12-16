"""Saca el contorno de las letras de VEEDOR (Plus Jakarta Sans, peso 800) y lo guarda como SVG para extruirlo en 3D."""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

raiz = Path(__file__).resolve().parent
fuente = TTFont(raiz / "fuentes" / "PlusJakartaSans.ttf")
if "fvar" in fuente:
    ejes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in fuente["fvar"].axes}
    print("ejes", ejes)
    fuente = instancer.instantiateVariableFont(fuente, {"wght": min(800, ejes["wght"][2])})
gs, cmap, hmtx = fuente.getGlyphSet(), fuente.getBestCmap(), fuente["hmtx"]
texto, x, trazos = "VEEDOR", 0, []
for ch in texto:
    nombre = cmap[ord(ch)]
    pen = SVGPathPen(gs)
    gs[nombre].draw(TransformPen(pen, (1, 0, 0, -1, x, 0)))  # y hacia abajo, como en SVG
    trazos.append(pen.getCommands())
    x += hmtx[nombre][0] + 95  # espacio extra: el bisel de la extrusión come ~36 unidades entre letras
alto = fuente["head"].unitsPerEm
svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-alto} {x} {alto}">' + "".join(f'<path d="{d}"/>' for d in trazos) + "</svg>"
(raiz / "logo.svg").write_text(svg, encoding="utf-8")
print("logo.svg", len(svg), "bytes; ancho", x, "alto", alto)

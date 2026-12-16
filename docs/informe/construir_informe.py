"""Construye docs/informe/Informe_Veedor.html y lo imprime a PDF con Chrome.
Uso: python construir_informe.py [--video URL] [--codigo URL]
Contenido, índice de figuras, índice de tablas y citas son enlaces internos; los números de página se calculan
en varias pasadas (se imprime, se buscan los títulos en el PDF y se vuelve a imprimir)."""
import argparse, base64, json, re, subprocess, tempfile, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--video", default="https://drive.google.com/file/d/1SMPEwYSNncpXJg38_p524IkGkcp89L1S/view?usp=sharing")
ap.add_argument("--codigo", default="https://github.com/Abondanshieri/Proyecto-U2-VisionIntegrada")
a = ap.parse_args()

NAVY, AZUL, CIELO, NARANJA, VERDE, GRIS, TINTA = "#0F2A6B", "#2457D6", "#E8F0FF", "#F08A24", "#0E9F8E", "#5B6575", "#1F2937"

# ------------------------------------------------------------------ referencias (se numeran por orden de primera cita)
REFS = {
 "yolo": "Jocher, G. y Qiu, J. (2024). *Ultralytics YOLO11*. https://github.com/ultralytics/ultralytics. Licencia AGPL-3.0; licencia empresarial en https://www.ultralytics.com/licensing",
 "yunet": "Wu, W., Peng, H. y Yu, S. (2023). YuNet: A Tiny Millisecond-level Face Detector. *Machine Intelligence Research*, 20, 656-665.",
 "sface": "Zhong, Y., Deng, W., Hu, J., Zhao, D., Li, X. y Wen, D. (2021). SFace: Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition. *IEEE Transactions on Image Processing*, 30, 2587-2598.",
 "zoo": "OpenCV Zoo. Modelos YuNet y SFace en formato ONNX. https://github.com/opencv/opencv_zoo",
 "bytetrack": "Zhang, Y. et al. (2022). ByteTrack: Multi-Object Tracking by Associating Every Detection Box. *European Conference on Computer Vision (ECCV 2022)*.",
 "coco": "Lin, T.-Y. et al. (2014). Microsoft COCO: Common Objects in Context. *European Conference on Computer Vision (ECCV 2014)*.",
 "oiv": "Kuznetsova, A. et al. (2020). The Open Images Dataset V4. *International Journal of Computer Vision*, 128, 1956-1981.",
 "tomasi": "Shi, J. y Tomasi, C. (1994). Good Features to Track. *IEEE Conference on Computer Vision and Pattern Recognition (CVPR 1994)*.",
 "lk": "Lucas, B. y Kanade, T. (1981). An Iterative Image Registration Technique with an Application to Stereo Vision. *International Joint Conference on Artificial Intelligence (IJCAI 1981)*.",
 "nister": "Nistér, D. (2004). An Efficient Solution to the Five-Point Relative Pose Problem. *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 26(6), 756-770.",
 "ley": "Congreso de la República del Perú (2011). *Ley N.º 29733, Ley de Protección de Datos Personales*, y su reglamento, aprobado por el Decreto Supremo N.º 016-2024-JUS.",
 "prensa": "Notas de prensa consultadas: El Popular (2022), suplantadores en la UNMSM; La República (2025), suplantación en la UNSA de Arequipa; Correo (Ica), postulantes con celulares; La República (2026), cámaras en el examen de la UNI.",
 "precios": "Precios de referencia consultados en tiendas peruanas en línea (2026): Panacompu (panacompu.com/peru) y Arteus (arteus.pe), cámaras Hikvision; Falabella Perú, switch TP-Link LS105GP; Mercado Libre Perú, mini PC Geekom A8.",
 "curso": "Universidad Nacional del Altiplano de Puno (2026). *Indicaciones del proyecto de la segunda unidad*. Curso de Visión Artificial, Escuela Profesional de Ingeniería de Sistemas.",
}

# ------------------------------------------------------------------ estado de cada pasada de construcción
LABELS = {}          # "f:flujo" -> "Figura 1", "t:modelos" -> "Tabla 2", "s:hitos" -> "sección 3"
TOC, FIGS, TABS, CIT = [], [], [], {}
nT = nF = 0

def reiniciar():
    global TOC, FIGS, TABS, CIT, nT, nF
    TOC, FIGS, TABS, CIT, nT, nF = [], [], [], {}, 0, 0

def nb(t):
    t = re.sub(r"S/\. ", "S/.\u00a0", t)
    return re.sub(r"(?<=\d) (?=\d{3}\b)", "\u00a0", t)

def cita(claves):
    out = []
    for k in claves:
        k = k.strip().lstrip("@")
        CIT.setdefault(k, len(CIT) + 1)
        out.append(f'<a href="#ref-{CIT[k]}">{CIT[k]}</a>')
    return '<span class="cita">[' + ", ".join(out) + "]</span>"

def md(t):
    if t.startswith("<"): return t
    t = nb(t).replace("&", "&amp;").replace("<", "&lt;")
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"\[@([\w@, ]+)\]", lambda m: cita(m.group(1).split(",")), t)
    t = re.sub(r"\{([fts]):(\w+)\}", lambda m: f'<a class="xr" href="#{m.group(1)}-{m.group(2)}">{LABELS.get(m.group(1) + ":" + m.group(2), "Figura ?")}</a>', t)
    t = re.sub(r"\[\[(ok|par|pen):(.+?)\]\]", r'<span class="chip \1">\2</span>', t)
    return t

def P(t): return f"<p>{md(t)}</p>"
def UL(items): return "<ul>" + "".join(f"<li>{md(i)}</li>" for i in items) + "</ul>"
def OL(items): return "<ol>" + "".join(f"<li>{md(i)}</li>" for i in items) + "</ol>"

def _titulo(nivel, texto, ident):
    TOC.append((nivel, texto, ident))
    m = re.match(r"^(\d+(?:\.\d+)?)\.?\s+(.*)$", texto)
    if m: LABELS[f"s:{ident}"] = f"sección {m.group(1)}"
    return m

def H1(texto, ident):
    m = _titulo(1, texto, ident)
    interior = f'<span class="num">{m.group(1)}</span> {md(m.group(2))}' if m else md(texto)
    return f'<h1 id="s-{ident}">{interior}</h1>'

def H2(texto, ident):
    _titulo(2, texto, ident)
    return f'<h2 id="s-{ident}">{md(texto)}</h2>'

def T(cab, filas, anchos, cap, ident, claro0=True):
    global nT; nT += 1
    LABELS[f"t:{ident}"] = f"Tabla {nT}"; TABS.append((nT, ident, cap))
    th = "".join(f'<th style="width:{w}%">{md(c)}</th>' for c, w in zip(cab, anchos))
    tr = "".join("<tr>" + "".join(f'<td class="{"k" if (j == 0 and claro0) else ""}">{md(str(c))}</td>' for j, c in enumerate(f)) + "</tr>" for f in filas)
    corta = " corta" if len(filas) <= 8 else ""
    return f'<div class="tabla{corta}" id="t-{ident}"><div class="cap"><b>Tabla {nT}.</b> {md(cap)}</div><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'

def F(svg, cap, ident, ancho="100%"):
    global nF; nF += 1
    LABELS[f"f:{ident}"] = f"Figura {nF}"; FIGS.append((nF, ident, cap))
    return f'<figure id="f-{ident}" style="width:{ancho}">{svg}<figcaption><b>Figura {nF}.</b> {md(cap)}</figcaption></figure>'

def CAJA(titulo, texto, tipo="info"):
    return f'<div class="caja {tipo}"><b>{titulo}</b> {md(texto)}</div>'

# ------------------------------------------------------------------ figuras (SVG)
def caja_svg(x, y, w, h, lineas, fill="#fff", stroke=AZUL, color=TINTA, size=13, titulo_color=None):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>'
    n = len(lineas); y0 = y + h / 2 - (n - 1) * size * 0.65 + size * 0.35
    for i, l in enumerate(lineas):
        peso = "800" if (i == 0 and n > 1) else "500"
        col = (titulo_color or color) if (i == 0 and n > 1) else color
        s += f'<text x="{x + w / 2}" y="{y0 + i * size * 1.3:.1f}" text-anchor="middle" font-size="{size}" font-weight="{peso}" fill="{col}">{l}</text>'
    return s

FLECHA = '<defs><marker id="f" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#475467"/></marker></defs>'
def flecha(x1, y1, x2, y2): return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#475467" stroke-width="1.8" marker-end="url(#f)"/>'
def SVG(w, h, cuerpo): return f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="DM Sans, Segoe UI, Arial, sans-serif">{FLECHA}{cuerpo}</svg>'

def fig_flujo():
    def paso(x, n, color, fondo, titulo, lineas):
        s = caja_svg(x, 18, 222, 112, [titulo] + lineas, fondo, color, titulo_color=color, size=13.5)
        return s + f'<circle cx="{x + 24}" cy="18" r="15" fill="{color}"/><text x="{x + 24}" y="23.5" text-anchor="middle" font-size="15" font-weight="800" fill="#fff">{n}</text>'
    return SVG(720, 146,
        paso(6, 1, AZUL, CIELO, "Inscripción", ["El alumno usa su celular:", "código QR, matrícula,", "consentimiento y 3 posturas"]) +
        paso(249, 2, VERDE, "#E3F6F3", "Examen", ["Una cámara fija mira los asientos;", "cada asiento queda con su dueño", "y el programa avisa los cambios"]) +
        paso(492, 3, NARANJA, "#FFF1DE", "Ronda", ["El vigilante recorre el salón", "con su celular y comprueba", "de cerca cada aviso"]) +
        flecha(230, 74, 246, 74) + flecha(473, 74, 489, 74))

def fig_arq():
    return SVG(720, 410,
        caja_svg(6, 132, 120, 84, ["Cámara fija", "iPhone en 4K", "(respaldo: webcam)"], CIELO, AZUL, titulo_color=AZUL, size=12.5) +
        f'<rect x="150" y="12" width="404" height="326" rx="16" fill="#F5F8FF" stroke="{NAVY}" stroke-width="2"/>' +
        f'<text x="352" y="36" text-anchor="middle" font-size="14" font-weight="800" fill="{NAVY}">Programa del examen · laptop sin tarjeta de video</text>' +
        caja_svg(166, 50, 176, 44, ["Lectura de video"], "#fff", AZUL, size=12.5) +
        caja_svg(166, 106, 176, 54, ["Rostros", "YuNet + SFace"], "#fff", AZUL, titulo_color=AZUL, size=12.5) +
        caja_svg(166, 172, 176, 54, ["Objetos y seguimiento", "YOLO11 + ByteTrack"], "#fff", AZUL, titulo_color=AZUL, size=12.5) +
        caja_svg(166, 238, 176, 88, ["Segunda mirada", "en recortes junto a cada", "rostro: YOLO11 y", "YOLOv8 (audífonos)"], "#fff", AZUL, titulo_color=AZUL, size=12.5) +
        caja_svg(372, 100, 166, 112, ["Reglas del examen", "asientos con dueño,", "alertas, señales de", "conducta y verificación"], "#E3F6F3", VERDE, titulo_color=VERDE, size=12.5) +
        caja_svg(372, 228, 166, 98, ["Ronda", "recorrido: sensores del", "celular + odometría", "visual"], "#FFF1DE", NARANJA, titulo_color=NARANJA, size=12.5) +
        caja_svg(584, 132, 130, 84, ["Pizarra", "interactiva", "(panel del examen)"], CIELO, AZUL, titulo_color=AZUL, size=12.5) +
        caja_svg(330, 362, 250, 40, ["Celular del vigilante (cámara y sensores)"], "#FFF1DE", NARANJA, size=12) +
        flecha(128, 174, 148, 174) + flecha(254, 94, 254, 105) + flecha(254, 160, 254, 171) + flecha(254, 226, 254, 237) +
        flecha(342, 74, 370, 124) + flecha(342, 133, 370, 150) + flecha(342, 199, 370, 172) + flecha(342, 282, 370, 196) +
        flecha(556, 156, 582, 168) + flecha(455, 212, 455, 227) + flecha(455, 360, 455, 328) +
        f'<text x="464" y="350" font-size="11" fill="{GRIS}">WebSocket</text>')

def fig_fases():
    xs = [60, 180, 300, 420, 540, 660]
    nombres = [["Línea base"], ["Idea y diseño"], ["Registro", "y ronda"], ["Cámara 4K", "y fiabilidad"], ["Más detección", "y verificación"], ["Ensayo y", "exposición"]]
    cols = [AZUL, AZUL, VERDE, VERDE, NARANJA, NAVY]
    s = f'<line x1="40" y1="46" x2="680" y2="46" stroke="{NAVY}" stroke-width="4" stroke-linecap="round"/>'
    for i, (x, c) in enumerate(zip(xs, cols)):
        s += f'<circle cx="{x}" cy="46" r="21" fill="{c}" stroke="#fff" stroke-width="3"/><text x="{x}" y="52" text-anchor="middle" font-size="17" font-weight="800" fill="#fff">{i + 1}</text>'
        for j, l in enumerate(nombres[i]):
            s += f'<text x="{x}" y="{92 + j * 16}" text-anchor="middle" font-size="12.5" font-weight="{"800" if j == 0 else "500"}" fill="{TINTA}">{l}</text>'
    return SVG(720, 128, s)

def fig_zonas():
    s = '<rect x="30" y="20" width="660" height="150" rx="14" fill="#EAF7EE" stroke="#7BC49A" stroke-width="2"/>'
    cols = ["#DCE8FF", "#E3F6F3", "#FFF1DE", "#F1E6FF"]
    for i in range(4):
        x0 = 30 + i * 165
        s += f'<rect x="{x0}" y="20" width="165" height="150" fill="{cols[i]}" opacity="0.75"/>'
        if i: s += f'<line x1="{x0}" y1="20" x2="{x0}" y2="170" stroke="#9AA7BD" stroke-width="1.4" stroke-dasharray="6 5"/>'
        cx = x0 + 82
        s += f'<polygon points="{cx},214 {x0 + 6},22 {x0 + 159},22" fill="{AZUL}" opacity="0.10"/>'
        s += f'<rect x="{cx - 18}" y="204" width="36" height="22" rx="6" fill="{NAVY}"/><circle cx="{cx}" cy="215" r="6" fill="#fff"/>'
        s += f'<text x="{cx}" y="244" text-anchor="middle" font-size="13" font-weight="800" fill="{NAVY}">Cámara {i + 1}</text>'
        s += f'<text x="{cx}" y="45" text-anchor="middle" font-size="12.5" font-weight="500" fill="{TINTA}">zona de ≈ 11 m</text>'
        for (dx, dy) in [(40, 90), (80, 112), (120, 84), (58, 138), (110, 140), (146, 120)]:
            s += f'<circle cx="{x0 + dx}" cy="{dy}" r="6" fill="{NARANJA}" opacity="0.9"/>'
    s += f'<text x="360" y="12" text-anchor="middle" font-size="13" font-weight="800" fill="#2F7A4D">Espacio abierto de unos 40 m de frente: cuatro cámaras, una por franja</text>'
    return SVG(720, 256, s)

def barras(filas, ancho_max, tope, h=30, etiqueta=210):
    out, y = "", 6
    for nombre, valor, texto, col in filas:
        w = ancho_max * valor / tope
        out += f'<text x="{etiqueta - 10}" y="{y + 19}" text-anchor="end" font-size="13" font-weight="500" fill="{TINTA}">{nombre}</text>'
        out += f'<rect x="{etiqueta}" y="{y}" width="{max(w, 3):.1f}" height="{h - 4}" rx="6" fill="{col}"/>'
        out += f'<text x="{etiqueta + w + 10:.1f}" y="{y + 19}" font-size="13" font-weight="800" fill="{NAVY}">{texto}</text>'
        y += h + 8
    return SVG(720, y + 2, out)

fig_cel = barras([("Detección normal", 74, "74 %", AZUL), ("Con segunda mirada", 86, "86 %", NARANJA)], 330, 100)
fig_alc = barras([("Webcam de la laptop", 1.3, "≈ 1,3 m", "#98A2B3"), ("iPhone 4K, lente normal", 9, "8 a 10 m", AZUL)], 330, 10)
fig_cost = barras([("Aula (PC y pantalla propias)", 1062, "S/. 1 062", AZUL), ("Espacio abierto, 4 cámaras", 3347, "S/. 3 347", VERDE),
                   ("Aula con PC nueva", 4261, "S/. 4 261", NARANJA), ("Espacio abierto con PC nueva", 6546, "S/. 6 546", NAVY)], 300, 6546)

# ------------------------------------------------------------------ contenido
def contenido():
    reiniciar()
    c = []; add = c.append

    add(H1("1. Resumen", "resumen"))
    add(P("Este informe presenta **Veedor**, un programa de visión artificial que ayuda a vigilar los exámenes presenciales de una universidad mientras ocurren. Hoy el control se concentra en la puerta: se revisa el documento, se pasa el detector de metales y se retira el celular. Después, durante horas, nadie vuelve a comprobar que cada persona sigue siendo quien dice ser ni que no haya sacado un aparato. Y revisar asiento por asiento no es posible cuando hay cientos de postulantes."))
    add(P("Veedor reúne las cuatro técnicas de la unidad en un solo programa. La **detección de objetos** encuentra personas, celulares, laptops y audífonos. El **seguimiento** mantiene la identidad de cada persona y de cada objeto de un cuadro al siguiente. El **reconocimiento facial** reconoce a cada alumno inscrito y deja fijo quién ocupa cada asiento. La **odometría visual**, junto con los sensores de un celular, registra el recorrido del vigilante que comprueba de cerca cada aviso."))
    add(P("Está pensado para **aulas universitarias** y para **espacios abiertos grandes**, como explanadas o campos deportivos donde se rinden exámenes masivos. El programa funciona en una laptop sin tarjeta de video, con una cámara fija en 4K y una pantalla, y se demostró en vivo en la exposición del curso. Las mediciones son preliminares y se hicieron con pocas personas. El análisis de factibilidad concluye que el sistema es viable técnica y operativamente, y que el hardware cuesta unos S/. 1 062 por aula si se aprovechan la computadora y la pantalla que ya existen. La licencia comercial del detector de objetos queda por cotizar."))
    add('<p class="clave"><b>Palabras clave:</b> visión artificial, reconocimiento facial, detección de objetos, seguimiento, odometría visual, control de exámenes.</p>')

    add(H1("2. Introducción", "intro"))
    add(H2("2.1 El problema", "problema"))
    add(P("En los exámenes de admisión, la seguridad se concentra en la puerta. Es un control necesario y bien establecido. Aun así, la prensa peruana ha informado de suplantadores detenidos en la Universidad Nacional Mayor de San Marcos (2022) y en la Universidad Nacional de San Agustín de Arequipa (2025), y de postulantes con celulares ocultos en Ica. Algunas universidades, como la Universidad Nacional de Ingeniería en 2026, ya instalaron cámaras en las aulas [@prensa]."))
    add(P("No encontramos ninguna fuente que documente cambios de persona *después* de la puerta. Por eso planteamos el problema como un **riesgo posible** y no como un hecho frecuente: el control ocurre una sola vez y el examen dura horas."))
    add(H2("2.2 Objetivos", "objetivos"))
    add(P("**Objetivo general.** Desarrollar y demostrar un programa que integre detección de objetos, seguimiento, odometría visual y reconocimiento facial para apoyar el control continuo de un examen presencial."))
    add(P("**Objetivos específicos.**"))
    add(UL(["Inscribir a los alumnos con su propio celular, de forma rápida y sin guardar sus fotos.",
            "Fijar al iniciar el examen quién ocupa cada asiento y avisar cuando algo cambia.",
            "Detectar aparatos prohibidos (celular, laptop, audífonos) a la vista.",
            "Permitir que un vigilante compruebe de cerca cada aviso, de modo que la decisión final sea siempre de una persona.",
            "Evaluar si es factible, técnica, operativa y económicamente, llevarlo a producción en aulas y en espacios abiertos."]))
    add(H2("2.3 Dónde se usa Veedor", "donde"))
    add(P("Veedor se diseñó para tres escenarios universitarios ({t:escenarios}). La regla que ordena todo es el tamaño del rostro: el reconocimiento necesita unos **50 píxeles** de rostro. Con una imagen de 1 440 píxeles de ancho eso da una ventana de unos 4 m; con 4K, de unos 11 m. Por eso una cámara 4K cubre una franja de unos 11 m de ancho a la distancia probada (8 a 10 m), y un espacio más grande se cubre con varias cámaras, cada una a cargo de su franja ({f:zonas})."))
    add(T(["Escenario", "Cámaras", "Reto principal", "Cómo lo resuelve Veedor", "Estado"], [
        ["Aula cerrada", "1 cámara fija 4K frente a los asientos", "Ver rostros y celulares a 8 o 10 m", "Reconocimiento con copias a varias escalas; segunda mirada junto a cada rostro", "[[ok:Probado]]"],
        ["Aula grande o auditorio", "2 o 3, una por zona", "Más personas y más distancia", "Cada cámara tiene su franja; la pizarra muestra todas las alertas juntas", "[[par:Diseñado]]"],
        ["Espacio abierto (explanada, campo deportivo)", "Varias cámaras de red a la intemperie, una por franja de ≈ 11 m", "Distancias mayores, luz cambiante, sol, viento y polvo", "Cámaras cableadas con protección contra lluvia, reparto en franjas y un vigilante por zona", "[[par:Diseñado]]"],
    ], [17, 20, 21, 30, 12], "Escenarios de uso. «Diseñado» significa que se calculó y se planeó, pero todavía no se probó en el lugar.", "escenarios"))
    add(F(fig_zonas(), "Espacio abierto de unos 40 m de frente cubierto con cuatro cámaras, una por franja de unos 11 m.", "zonas"))
    add(H2("2.4 Alcance y límites", "alcance"))
    add(P("Veedor **avisa y ayuda a comprobar; no sanciona**. Se probó con los integrantes del equipo y con compañeros presentes en el aula, no con un salón completo de postulantes ni al aire libre. No se reentrenó ningún modelo con fotos propias: se usaron modelos ya entrenados y se midieron con datos del equipo. Los audífonos y las señales de conducta están implementados, pero no se validaron con suficientes personas."))

    add(H1("3. Hitos del proyecto", "hitos"))
    add(P("La {t:hitostabla} resume cada hito que pide el curso [@curso]: qué pregunta responde, cómo lo responde Veedor y en qué estado quedó. Se marcó con honestidad lo que quedó incompleto; los detalles están en las secciones indicadas."))
    add(T(["Hito", "Pregunta que responde", "Cómo lo responde Veedor", "Estado"], [
        ["Detección de objetos", "¿Qué objetos hay en el entorno?", "Encuentra personas, celulares y laptops (YOLO11) y audífonos y tabletas (YOLOv8 Open Images), en la imagen completa y en recortes. Con un celular a 1 m lo detecta en 74 % de los cuadros, y en 86 % con la segunda mirada.", "[[par:Parcial]]"],
        ["Seguimiento", "¿Qué personas y objetos sigue?", "ByteTrack asigna un número a cada persona y objeto y lo mantiene entre cuadros. Cada asiento conserva su titular y avisa si alguien se mueve o llega tarde.", "[[ok:Cumplido]]"],
        ["Odometría visual", "¿Dónde está la cámara que se mueve?", "Implementación propia que sigue el movimiento de la cámara del vigilante. Los metros salen de los pasos y la brújula del celular, porque con una sola cámara no hay escala. Se validó con escenas sintéticas; falta probarla caminando con un celular real.", "[[par:Parcial]]"],
        ["Reconocimiento facial", "¿A quién ve?", "YuNet y SFace comparan cada rostro con las huellas de los inscritos. Reconoció rostros a 8 o 10 m con una cámara 4K.", "[[ok:Cumplido]]"],
        ["Funcionamiento", "¿Funciona en vivo?", "Se demostró en la exposición. Fallaron algunos celulares y la señal de movimiento sospechoso ({s:exposicion}).", "[[par:Parcial]]"],
        ["Dataset, procesamiento y modelos", "¿Con qué datos y cómo se procesan las imágenes?", "Datos propios: huellas de los inscritos. Procesamiento: copias a varias escalas, nitidez, ampliación de rostros chicos. No se reentrenó ningún modelo.", "[[par:Parcial]]"],
        ["Integración y código", "¿Todo corre como un solo programa?", "Un solo programa con hilos, 184 pruebas automáticas y código público.", "[[ok:Cumplido]]"],
        ["Factibilidad técnica, operativa y económica", "¿Se puede llevar a producción?", "Análisis en la {s:factibilidad}, con costos en soles para un aula y para un espacio abierto.", "[[ok:Cumplido]]"],
        ["Conclusiones y recomendaciones", "¿Qué aprendimos y qué sigue?", "Conclusiones y mejoras para producción en la {s:conclusiones}.", "[[ok:Cumplido]]"],
        ["Informe y video comercial", "¿Se entregó el material?", "Informe en PDF con enlaces al código y al video. El video dura 37 segundos, pero es una animación del concepto y no una grabación del programa.", "[[par:Parcial]]"],
    ], [17, 20, 51, 12], "Hitos del proyecto y su estado.", "hitostabla"))

    add(H1("4. Descripción de la solución", "solucion"))
    add(H2("4.1 Cómo se usa", "uso"))
    add(P("Veedor se usa en tres momentos ({f:flujo}). En la **inscripción**, cada alumno escanea un código QR, escribe su código de matrícula de seis números, acepta el consentimiento y mira a la cámara de su celular. Luego gira un poco la cabeza a cada lado para que el programa lo conozca desde varios ángulos. Al terminar, el programa guarda una huella numérica del rostro y descarta las fotos."))
    add(P("En el **examen**, una cámara fija mira los asientos. Al pulsar «Iniciar examen» se fija quién ocupa cada asiento. Desde ese momento el programa avisa si aparece una persona no inscrita, si alguien cambia de asiento o si se ve un celular o una laptop."))
    add(P("En la **ronda**, un vigilante recorre el salón con su celular. La pizarra le indica qué avisos faltan por comprobar. Al apuntar al rostro desde menos de un metro, el celular lo compara con el titular esperado y resuelve el aviso como falsa alarma o como confirmado ({f:pantallas})."))
    add(F(fig_flujo(), "Los tres momentos de uso de Veedor.", "flujo"))
    add(F('<img src="figuras/pantallas_celular.png" style="width:100%">', "Pantallas del celular: inscripción (inicio y guía de postura) e inicio de la ronda. No se muestran capturas de la pizarra con personas, para no exponer datos biométricos de terceros.", "pantallas", "92%"))

    add(H2("4.2 Arquitectura e integración de las cuatro técnicas", "arquitectura"))
    add(P("El programa se organiza en hilos independientes que comparten el último cuadro de video ({f:arq}). Un hilo lee la cámara, otro busca y reconoce rostros, otro detecta y sigue objetos, y otro hace una **segunda mirada** en recortes alrededor de cada rostro, donde un celular lejano se ve más grande. Un motor de reglas, que no depende de la cámara ni de los modelos, recibe esos resultados y decide las alertas."))
    add(P("La ronda se conecta con el programa por una sola conexión WebSocket que viaja por un túnel público (ngrok). Se eligió una sola conexión porque el plan gratuito del túnel limita las peticiones mensuales."))
    add(F(fig_arq(), "Arquitectura de Veedor. Las flechas indican el sentido de los datos.", "arq", "96%"))
    add(T(["Técnica del curso", "Qué resuelve en Veedor", "Herramienta"], [
        ["Detección de objetos", "Encuentra personas, celulares, laptops, audífonos y tabletas.", "YOLO11 «nano» [@yolo] y YOLOv8 «nano» con Open Images [@oiv]"],
        ["Seguimiento", "Mantiene la identidad de cada persona y objeto entre cuadros.", "ByteTrack [@bytetrack]"],
        ["Reconocimiento facial", "Dice quién es cada rostro y fija el titular de cada asiento.", "YuNet [@yunet] para detectar y SFace [@sface] para la huella de 128 números"],
        ["Odometría visual", "Sigue el movimiento de la cámara del vigilante; los metros salen de los sensores del celular.", "Implementación propia con puntos de Shi-Tomasi [@tomasi], flujo óptico de Lucas-Kanade [@lk] y matriz esencial [@nister]"],
    ], [20, 42, 38], "Cómo se integran las cuatro técnicas.", "tecnicas"))

    add(H2("4.3 Modelos, datos y procesamiento de imágenes", "modelos"))
    add(P("Todos los modelos son **preentrenados** y corren en CPU con ONNX Runtime. Exportar YOLO a formato ONNX duplicó la velocidad: 16 ms contra 32 ms por imagen a 320 píxeles. El modelo mediano (YOLO11 «s») se descartó porque resultó 2,6 veces más lento que el «nano»: 88 ms contra 36 ms por imagen a 640 píxeles en la laptop de desarrollo, una HP 15 con Ryzen 7 7730U y 15 GB de RAM, sin tarjeta de video."))
    add(T(["Modelo", "Origen y datos de entrenamiento", "Función", "Tamaño"], [
        ["YOLO11 «nano»", "Ultralytics; colección COCO de 80 clases [@coco]", "Personas, celulares y laptops, en la imagen completa y en recortes", "10,7 MB"],
        ["YOLOv8 «nano» Open Images", "Ultralytics; Open Images V7 de 601 clases [@oiv]", "Audífonos y tabletas, solo alrededor de la cabeza", "14,2 MB"],
        ["YuNet", "OpenCV Zoo [@zoo]", "Caja del rostro y 5 puntos: ojos, nariz y comisuras", "0,2 MB"],
        ["SFace", "OpenCV Zoo [@zoo]", "Huella del rostro de 128 números", "38,7 MB"],
    ], [20, 31, 33, 16], "Modelos utilizados (tamaños en formato ONNX).", "modelos"))
    add(P("**Datos propios.** El conjunto de datos propio son las huellas de los alumnos inscritos y las mediciones hechas en el aula. En la inscripción se toman cinco imágenes de frente y tres de cada lado. El servidor se queda con las tres más nítidas de frente y las dos más nítidas de cada lado. De cada toma se calculan cinco huellas: la original y cuatro copias reducidas a rostros de 36, 48, 64 y 90 píxeles, para poder reconocer a distancia. Cada persona queda con 35 huellas."))
    add(P("**Procesamiento de imágenes.** En el examen, cada asiento promedia sus cinco mejores tomas según la nitidez, medida con la varianza del laplaciano. Una toma muy borrosa no puede acusar a nadie. A los rostros menores de 56 píxeles se les amplía el recorte al doble con interpolación Lanczos antes de reconocerlos. Una huella se acepta si su parecido con el inscrito supera 0,363, el umbral recomendado para SFace, y además supera en al menos 0,08 al segundo candidato."))
    add(CAJA("Limitación declarada.", "No se reentrenó ni se ajustó ningún modelo con fotos propias del aula. El umbral de reconocimiento se calibró con cuatro personas; ampliar esa calibración es un trabajo pendiente ({s:propuestas}).", "warn"))

    add(H2("4.4 Reglas del examen y verificación", "reglas"))
    add(P("Los asientos no están predefinidos: cada rostro visto crea un lugar y, al iniciar el examen, se fija su titular. Las alertas son **rojas** cuando acusan un hecho concreto y **ámbar** cuando solo son una señal para que alguien vaya a mirar."))
    add(T(["Alerta", "Condición", "Color"], [
        ["Persona no registrada", "Rostro de frente, de 50 píxeles o más y nítido, que no coincide con nadie durante 4 segundos.", "Roja"],
        ["Otra persona en este sitio / Cambio de sitio", "El asiento pasa a ser ocupado por otra persona inscrita, o alguien ocupa un asiento distinto al suyo.", "Roja"],
        ["Llegó después del inicio", "Una persona aparece después de pulsar «Iniciar examen».", "Roja"],
        ["Celular / Laptop", "Visto dos veces en 3 segundos cerca de un asiento.", "Roja"],
        ["Audífonos", "Vistos dos veces en 12 segundos alrededor de la cabeza.", "Roja"],
        ["Mira a los lados con frecuencia", "Ocho giros sostenidos de la cabeza en un minuto.", "Ámbar"],
        ["Se mueve mucho", "Movimiento del rostro de 0,6 anchos de cara por segundo, sostenido.", "Ámbar"],
    ], [29, 61, 10], "Alertas del programa.", "alertas"))
    add(P("Cuando una alerta compromete la identidad de alguien queda «por verificar». El vigilante la elige en su celular y apunta al rostro desde menos de un metro. El programa pide tres lecturas claras e iguales antes de dar un veredicto, y resuelve la alerta como **falsa alarma** (era el titular, o sí está inscrito) o como **confirmada** (otra persona, o nadie inscrito). La foto tomada de cerca reemplaza a la de la cámara fija como evidencia. Las señales de conducta no se resuelven por rostro: el vigilante las observa y decide con dos botones."))
    add(P("**Privacidad.** El rostro es un dato sensible según la Ley N.º 29733 y su reglamento [@ley]. Por eso Veedor pide consentimiento en la inscripción, guarda solo huellas numéricas y no fotos, mantiene los datos en la propia computadora y los borra al terminar."))

    add(H1("5. Mejoras para producción", "mejoras"))
    add(P("Esta sección reúne las mejoras que hacen de Veedor un producto para aulas y espacios abiertos. Primero están las que ya forman parte del programa; después, las que se proponen para la versión de producción y todavía no se implementan ni se prueban."))
    add(H2("5.1 Mejoras ya incluidas", "incluidas"))
    add(T(["Mejora", "Qué resuelve", "Estado"], [
        ["Cámara fija en 4K con respaldo automático", "Alcanza 8 o 10 m, contra 1,3 m de la webcam; si la cámara falla, pasa sola a la de respaldo.", "[[ok:Incluida]]"],
        ["Registro con tres posturas", "Reconoce mejor a la persona aunque mire de lado.", "[[ok:Incluida]]"],
        ["Margen entre candidatos y estado «dudoso»", "Evita asignar a una persona el código de otra parecida.", "[[ok:Incluida]]"],
        ["Mejores tomas por nitidez", "Una imagen borrosa no puede acusar a nadie.", "[[ok:Incluida]]"],
        ["Segunda mirada en recortes junto a cada rostro", "Un celular lejano se ve más grande y se detecta más veces.", "[[ok:Incluida]]"],
        ["Verificación de cerca con la ronda", "El vigilante confirma o descarta cada aviso; decide siempre una persona.", "[[ok:Incluida]]"],
        ["Una sola conexión por cuadro de la ronda", "Evita agotar el límite del túnel gratuito.", "[[ok:Incluida]]"],
    ], [34, 52, 14], "Mejoras que ya están en el programa.", "incluidas"))
    add(H2("5.2 Mejoras propuestas para la versión de producción", "propuestas"))
    add(T(["Mejora", "Qué resuelve", "Estado"], [
        ["Ampliar a unos 10 s la ventana de aparatos y revisar más zonas por pasada", "Hoy cada persona se revisa cada 2 o 3 s y la alerta pide verla 2 veces en 3 s, por eso fallan celulares con muchos rostros.", "[[par:Diseñada]]"],
        ["Contar un giro de cabeza con una sola lectura cuando van espaciadas, y calcular los umbrales según la velocidad real", "Con 4K se procesan 1 a 3 rostros por segundo y la señal de conducta casi nunca se activa.", "[[par:Diseñada]]"],
        ["Varias cámaras de red por zonas, cada una a cargo de una franja de ≈ 11 m", "Permite cubrir auditorios y espacios abiertos grandes.", "[[par:Diseñada]]"],
        ["Cámaras de exterior con protección contra lluvia y polvo, parasol y alimentación por el cable de red", "Permite trabajar al aire libre con sol y viento.", "[[pen:Por definir]]"],
        ["Un equipo de más potencia por zona (mini PC o tarjeta de video)", "Mantiene los cuadros por segundo cuando hay varias cámaras 4K.", "[[pen:Por definir]]"],
        ["Dataset propio y ajuste fino del detector en la nube (Colab o Kaggle)", "Mejora celulares pequeños, lejanos y audífonos.", "[[pen:Pendiente]]"],
        ["Calibrar el umbral de reconocimiento con más personas, incluidas personas no inscritas", "Reduce confusiones entre personas parecidas.", "[[pen:Pendiente]]"],
        ["Detector con licencia permisiva o licencia empresarial de Ultralytics", "Permite ofrecer Veedor como producto cerrado.", "[[pen:Por decidir]]"],
        ["Piloto con consentimiento informado y salón completo", "Mide el efecto real sobre el tiempo de vigilancia y los falsos avisos.", "[[pen:Pendiente]]"],
    ], [38, 47, 15], "Mejoras propuestas. «Diseñada» significa que ya se definió cómo hacerla, pero no se implementó ni se probó.", "propuestas"))

    add(H1("6. Proceso de desarrollo", "proceso"))
    add(P("El programa se construyó paso a paso ({f:fases}). Cada paso dejó una versión que funcionaba y se probaba antes de seguir."))
    add(F(fig_fases(), "Pasos del desarrollo.", "fases"))
    add(H2("6.1 Paso a paso", "pasos"))
    add(P("**Paso 1. Línea base.** Se midió cuánto tarda YOLO en la laptop (36 ms por imagen a 640 píxeles el modelo «nano») y se armó el esqueleto del programa. Con video sintético, el flujo completo de detección, seguimiento, rostros y odometría visual corrió a 23,6 cuadros por segundo."))
    add(P("**Paso 2. Idea y diseño.** Se eligió el control de exámenes. Se decidió que los asientos no estuvieran predefinidos, sino que se fijaran al iniciar el examen. Se construyó el registro por enlace (código de matrícula y una mirada) y la primera pantalla del examen."))
    add(P("**Paso 3. Registro y ronda.** Se agregó la ronda del vigilante, que usa los sensores del celular, y el registro con tres posturas para reconocer mejor a cada persona."))
    add(P("**Paso 4. Cámara 4K y fiabilidad.** Se pasó a un iPhone en 4K como cámara fija, con cierre limpio y cámara de respaldo. Una falsa identificación entre compañeros parecidos llevó a exigir un margen entre candidatos y a no acusar ante la duda."))
    add(P("**Paso 5. Más detección y verificación.** Se sumaron la segunda mirada en recortes, la detección de laptops y audífonos, las señales de conducta y la verificación dirigida de las alertas con la ronda."))
    add(P("**Paso 6. Ensayo y exposición.** Una verificación automática de 11 revisiones comprueba todo el sistema antes de empezar. Se preparó la guía de exposición, se hizo el video comercial y se demostró el programa en vivo."))
    add(H2("6.2 Problemas encontrados y cómo se resolvieron", "problemas"))
    add(P("Gran parte del aprendizaje vino de problemas que aparecieron al probar ({t:problemastabla})."))
    add(T(["Problema encontrado", "Causa", "Solución adoptada"], [
        ["La odometría visual dibujaba un garabato, no el recorrido.", "Con una sola cámara no hay escala: el movimiento de cada cuadro sale con largo unitario.", "Los metros salen de los pasos y la brújula del celular; la cámara confirma que hay movimiento y la odometría queda de respaldo."],
        ["`recoverPose` de OpenCV 5 daba soluciones erróneas.", "Con poca distancia entre cuadros descarta la solución correcta.", "Prueba de quiralidad propia con las cuatro soluciones de la matriz esencial."],
        ["La búsqueda de rostros iba lenta (2,8 pasadas por segundo).", "La sesión de ONNX Runtime que crea Ultralytics deja hilos girando.", "Se desactiva la espera activa: 6,3 pasadas por segundo."],
        ["La webcam no reconocía a más de 1,3 m.", "Su resolución máxima es 1280×720.", "El alcance depende de la resolución, no del lente: con un iPhone en 4K se reconoció a 8 o 10 m."],
        ["La app del iPhone se colgaba y el video se congelaba.", "Solo atiende a un cliente y se traba con conexiones que no piden video.", "Lector propio con reconexión, cierre limpio y cámara de respaldo automática."],
        ["A un compañero se le asignó el código de otro.", "Dos personas distintas llegan a parecerse hasta 0,55, sobre el umbral de 0,363.", "Margen de 0,08 sobre el segundo candidato, registro con tres posturas y verificación de cerca."],
        ["El plan gratuito del túnel (ngrok) se agotaría.", "Admite 20 000 peticiones al mes y un cuadro por petición las excede.", "Todos los cuadros viajan por una sola conexión WebSocket."],
        ["La red de la universidad no dejaba ver el iPhone.", "Aísla a los equipos entre sí.", "La laptop se conecta al punto de acceso del propio iPhone."],
    ], [28, 33, 39], "Problemas resueltos durante el desarrollo.", "problemastabla"))

    add(H1("7. Pruebas y resultados", "pruebas"))
    add(H2("7.1 Resultados medidos", "medidos"))
    add(P("Las cifras salen de pruebas cortas hechas con pocas personas. Deben leerse como **preliminares**."))
    add(T(["Prueba", "Condiciones", "Resultado"], [
        ["Velocidad", "Laptop sin tarjeta de video, webcam", "30 cuadros por segundo; unas 5 revisiones de rostros y 5 de objetos por segundo."],
        ["Velocidad con cámara 4K", "iPhone por su punto de acceso", "8 a 9 cuadros por segundo y 1 a 5 revisiones de rostros por segundo."],
        ["Alcance de la webcam", "Una persona a distintas distancias", "Reconoce hasta unos 1,3 m."],
        ["Alcance del iPhone", "4K, lente normal, 6 a 8 personas sentadas, 25 s", "Rostros de 53 a 72 px reconocidos a 8 o 10 m."],
        ["Detección de celular", "Una persona a 1 m, webcam, 20 s", "74 % de los cuadros con la detección normal y 86 % sumando la segunda mirada. Sin celular: 0 falsas alarmas en 63 cuadros."],
        ["Parecido entre personas distintas", "Huellas de cuatro inscritos", "Hasta 0,55, con umbral de 0,363."],
        ["Pruebas automáticas", "Código completo", "184 pruebas en verde."],
    ], [24, 31, 45], "Resultados de las pruebas.", "resultados"))
    add(F(fig_cel, "Detección de un celular a 1 m (porcentaje de cuadros con el celular detectado).", "cel"))
    add(F(fig_alc, "Alcance de reconocimiento según la cámara (metros).", "alc"))
    add(H2("7.2 Lo observado en la exposición y sus causas", "exposicion"))
    add(P("En la exposición el programa funcionó en vivo, pero **no detectó todos los celulares y no activó la señal de movimiento sospechoso**. Al revisar el código encontramos las causas:"))
    add(UL(["**Celulares.** Con muchos rostros a la vista, la segunda mirada revisa seis zonas por pasada y hace cerca de una pasada por segundo. Cada persona se revisa solo cada dos o tres segundos, pero la alerta exige verlo dos veces en tres segundos, y casi nunca coinciden. Además, a 8 o 10 m el celular mide solo 25 a 35 píxeles y la pasada completa casi no lo ve.",
            "**Movimiento.** Con la cámara en 4K el programa procesa de 1 a 3 rostros por segundo y un giro de cabeza dura cerca de un segundo. La regla pide dos lecturas seguidas de lado, y casi nunca se cumplen. Además, el umbral de ocho giros por minuto no se validó con personas."]))
    add(P("Las mejoras para corregirlo ya están definidas en la {s:propuestas}."))

    add(H1("8. Análisis de factibilidad", "factibilidad"))
    add(H2("8.1 Factibilidad técnica", "tecnica"))
    add(P("El sistema funciona hoy con equipos comunes: una computadora de ocho núcleos sin tarjeta de video, una cámara fija y una pantalla. Lo respaldan el rendimiento medido (30 cuadros por segundo con webcam y reconocimiento a 8 o 10 m con cámara 4K) y las 184 pruebas automáticas. Los riesgos técnicos son:"))
    add(UL(["**Alcance.** Depende de la resolución de la cámara. Un salón grande o un espacio abierto necesita varias cámaras, una por franja ({f:zonas}).",
            "**Exterior.** Al aire libre hay que proteger las cámaras de lluvia y polvo, y controlar el sol de frente; esto aún no se probó.",
            "**Red.** Las redes institucionales pueden aislar los equipos. En producción se recomienda cámara con cable de red.",
            "**Fiabilidad.** El reconocimiento puede confundir a personas parecidas. Por eso el sistema nunca decide solo y verifica de cerca.",
            "**Licencia.** El detector YOLO usa la licencia AGPL-3.0 ({s:economica})."]))
    add(H2("8.2 Factibilidad operativa", "operativa"))
    add(P("**Procedimiento.** Antes del examen se inscribe a los alumnos con el código QR, una sola vez. Luego se coloca la cámara y se inicia el programa. Durante el examen participan una persona en la pantalla y un vigilante con su celular; en un espacio abierto, un vigilante por zona. Al terminar, se borran las huellas. Los alumnos solo necesitan su celular para inscribirse."))
    add(P("**Capacitación.** El manejo se reduce a dos pantallas: el panel y la ronda. Un comando de verificación (`verificar.py`) comprueba antes del examen que todo esté listo."))
    add(P("**Privacidad.** Se aplica la Ley N.º 29733 [@ley]: consentimiento expreso, solo huellas numéricas, datos en la propia computadora y borrado al terminar. Las imágenes de la inscripción cruzan un túnel de internet hasta la computadora, sin almacenarse en el camino."))
    add(P("**Responsabilidad.** El programa no sanciona. Una alerta puede ser falsa; por eso existe la verificación de cerca y decide siempre una persona."))
    add(H2("8.3 Factibilidad económica", "economica"))
    add(P("Se estimó el costo con precios de referencia de tiendas peruanas en línea [@precios], que pueden variar. Las líneas marcadas como *supuesto* son estimaciones del equipo que falta validar con cotizaciones."))
    add(T(["Concepto (por aula)", "Costo (S/.)", "Origen"], [
        ["Cámara fija 4K (8 MP) con alimentación por cable de red", "545", "Tiendas peruanas (Hikvision de 8 MP)"],
        ["Switch de 5 puertos con alimentación PoE", "167", "Falabella (TP-Link LS105GP)"],
        ["Cable de red y soporte", "150", "Supuesto"],
        ["Instalación y configuración (4 horas a S/. 50)", "200", "Supuesto"],
        ["**Subtotal con computadora y pantalla existentes**", "**1 062**", ""],
        ["Mini PC (Ryzen 7, 16 GB, 1 TB), solo si el aula no tiene computadora", "3 199", "Mercado Libre (Geekom A8)"],
        ["**Total con computadora nueva**", "**4 261**", ""],
        ["Licencia empresarial del detector (Ultralytics)", "A cotizar", "Precio no público [@yolo]"],
        ["Soporte y actualizaciones", "A cotizar", ""],
    ], [58, 14, 28], "Costo de implementación de un aula.", "costos", claro0=False))
    add(P("**Espacio abierto.** Para un frente de unos 40 m hacen falta cuatro cámaras ({f:zonas}). Con los mismos precios, cuatro cámaras cuestan S/. 2 180. Un switch PoE de 5 puertos alcanza para las cuatro cámaras y la computadora. Sumando cables y soportes (S/. 600, supuesto) y la instalación (S/. 400, supuesto), el total es de **S/. 3 347** con computadora y pantalla existentes, y de **S/. 6 546** con una mini PC nueva. No incluye postes, carcasas de exterior, energía ni internet, que dependen del lugar y están por cotizar."))
    add(F(fig_cost, "Inversión estimada en soles: un aula y un espacio abierto de cuatro cámaras.", "inversion"))
    add(P("**Diez aulas.** La inversión sería de S/. 10 620 si se usan las computadoras y pantallas existentes y de S/. 42 610 si hay que comprar una computadora por aula, sin contar la licencia ni el soporte."))
    add(P("**Modelo de negocio.** Se propone una instalación inicial más una suscripción anual de soporte y actualizaciones, por universidad o por aula. Como ejemplo hipotético, con una suscripción de S/. 1 200 por aula al año, la inversión de S/. 1 062 se recuperaría en unos 11 meses y la de S/. 4 261 en unos 3,6 años. Eso muestra que la viabilidad depende de aprovechar la computadora que ya existe. No se cuantificaron ahorros, como menos vigilantes, porque no se midieron."))
    add(CAJA("Licencia.", "YuNet y SFace son de código abierto. YOLO se distribuye bajo AGPL-3.0: para ofrecer Veedor como producto cerrado hace falta una licencia empresarial de Ultralytics o reemplazar el detector por uno de licencia permisiva. Es el principal punto pendiente de la factibilidad económica y legal.", "warn"))

    add(H1("9. Video comercial y código fuente", "enlaces"))
    add(P("El video comercial dura 37 segundos. El original está en 1920×1080 a 30 cuadros por segundo y la copia enlazada, más liviana, en 1280×720. Tiene narración con voz neuronal y música. Cuenta el problema (el control se hace una vez, en la puerta), por qué revisar asiento por asiento sería interminable y cómo Veedor lo hace con cámaras y por zonas. Es una **animación ilustrativa del concepto**, no una grabación del programa; el funcionamiento real se mostró en vivo en la exposición."))
    add(T(["Entregable", "Enlace"], [
        ["Video comercial", f'<a href="{a.video}">{a.video}</a>' if a.video else '<span class="chip pen">Enlace por completar</span>'],
        ["Código fuente", f'<a href="{a.codigo}">{a.codigo}</a>'],
    ], [24, 76], "Enlaces de los entregables.", "entregables"))

    add(H1("10. Conclusiones y recomendaciones", "conclusiones"))
    add(H2("10.1 Conclusiones", "concl"))
    add(OL(["Se integraron la detección de objetos, el seguimiento, el reconocimiento facial y la odometría visual en un solo programa, que corre en una laptop sin tarjeta de video y se demostró en vivo.",
            "El alcance del reconocimiento depende más de la **resolución** de la cámara que del lente: con 4K se reconoció a 8 o 10 m, contra 1,3 m de la webcam.",
            "El reconocimiento facial puede confundir a personas parecidas. El margen entre candidatos, el estado «dudoso» y la verificación de cerca con la ronda reducen el riesgo de acusar a la persona equivocada.",
            "El sistema es viable técnica y operativamente para aulas, y está diseñado para auditorios y espacios abiertos mediante varias cámaras por zonas. Económicamente es accesible: unos S/. 1 062 por aula con los equipos existentes y unos S/. 3 347 para un espacio abierto de cuatro cámaras, con la licencia del detector por cotizar.",
            "La detección de celulares y las señales de conducta quedaron por debajo de lo esperado en la exposición. Las causas están identificadas y son corregibles."]))
    add(H2("10.2 Recomendaciones", "recom"))
    add(OL(["Reunir fotos del aula, etiquetarlas y ajustar el detector con un dataset propio (hito pendiente de la {s:hitos}).",
            "Implementar y validar las mejoras de la {s:propuestas}, empezando por la ventana de aparatos y el conteo de giros.",
            "Calibrar el umbral de reconocimiento con más personas, incluidas personas no inscritas.",
            "Probar con un salón completo y con varias cámaras por zonas, primero en un auditorio y luego al aire libre.",
            "Resolver la licencia del detector antes de cualquier uso comercial.",
            "Grabar un video corto del programa funcionando, para reemplazar o acompañar la animación del concepto."]))

    add(H1("Referencias", "referencias"))
    add("@@REFERENCIAS@@")

    add(H1("Anexo A. Estructura del código", "anexo"))
    add(P("El código tiene unas 2 400 líneas de Python en el programa, 1 000 de páginas web, 900 de scripts de apoyo y 2 100 de pruebas (184 pruebas automáticas)."))
    add(T(["Módulo", "Responsabilidad"], [
        ["`examen.py`", "Reglas del examen: asientos, alertas, señales de conducta y verificación. No depende de cámaras ni de modelos."],
        ["`motor_examen.py`", "Hilos del programa: lectura de video, rostros, objetos, segunda mirada, cámara de respaldo y evidencia."],
        ["`face.py`, `memoria.py`", "Detección y reconocimiento de rostros, galería de huellas, nitidez y mejores tomas."],
        ["`detector.py`, `capture.py`", "YOLO y seguimiento; lectura de video de archivo, cámara o celular con reconexión."],
        ["`ronda.py`, `vo.py`", "Ronda del vigilante, pasos y rumbo del celular, verificación dirigida y odometría visual."],
        ["`registro.py`, `panel.py`", "Inscripción por QR y panel de la pizarra."],
        ["`scripts/verificar.py`", "Revisión de punta a punta antes del examen."],
    ], [30, 70], "Módulos principales.", "modulos"))
    return "\n".join(c)

# ------------------------------------------------------------------ portada, índices y página
def bloque_indice(PAG):
    f = ""
    for nivel, t, ident in TOC:
        f += f'<a class="ti n{nivel}" href="#s-{ident}"><span class="tt">{md(t)}</span><span class="dots"></span><span class="pg">{PAG.get("s:" + ident, "–")}</span></a>'
    g = "".join(f'<a class="ti n2" href="#f-{i}"><span class="tt"><b>Figura {n}.</b> {md(cp)}</span><span class="dots"></span><span class="pg">{PAG.get(f"f:{n}", "–")}</span></a>' for n, i, cp in FIGS)
    h = "".join(f'<a class="ti n2" href="#t-{i}"><span class="tt"><b>Tabla {n}.</b> {md(cp)}</span><span class="dots"></span><span class="pg">{PAG.get(f"t:{n}", "–")}</span></a>' for n, i, cp in TABS)
    return (f'<section class="indice"><h1 class="sin">Contenido</h1>{f}</section>'
            f'<section class="indice"><h1 class="sin">Índice de figuras</h1>{g}<h1 class="sin" style="margin-top:9mm">Índice de tablas</h1>{h}</section>')

def referencias():
    out = ""
    for k, n in sorted(CIT.items(), key=lambda kv: kv[1]):
        out += f'<p class="ref" id="ref-{n}"><span class="rn">[{n}]</span> {md(REFS[k])}</p>'
    faltan = [k for k in REFS if k not in CIT]
    if faltan: print("referencias sin citar:", faltan)
    return out

escudo = base64.b64encode((AQUI / "assets" / "escudo-unap.png").read_bytes()).decode()
def caratula():
    enl = lambda u: f'<a href="{u}">{u}</a>' if u.startswith("http") else u
    return f'''
<section class="caratula">
  <div class="banda">
    <div class="uni">UNIVERSIDAD NACIONAL DEL ALTIPLANO DE PUNO</div>
    <div class="fac">Facultad de Ingeniería Mecánica Eléctrica, Electrónica y Sistemas</div>
    <div class="esc">Escuela Profesional de Ingeniería de Sistemas</div>
  </div>
  <div class="escudo"><img src="data:image/png;base64,{escudo}"></div>
  <div class="curso">VISIÓN ARTIFICIAL · X CICLO · GRUPO B · 2026-II</div>
  <div class="tipo">Proyecto de la segunda unidad</div>
  <div class="titulo">Veedor</div>
  <div class="lema">Control continuo de exámenes presenciales con visión artificial</div>
  <div class="tecnicas"><span>Detección de objetos</span><span>Seguimiento</span><span>Odometría visual</span><span>Reconocimiento facial</span></div>
  <div class="cols">
    <div class="tarjeta"><div class="rot">DOCENTE</div><div class="nom">Ing. Fernández Chambi, Mayenka</div></div>
    <div class="tarjeta"><div class="rot">PRESENTADO POR</div>
      <div class="nom">Arela Mamani, Franco Abondanshieri</div><div class="nom">Apaza Mamani, Gian Marco</div>
      <div class="nom">Quispe Quispe, Shamely Angeles</div><div class="nom">Layme Maquera, Jhon Clinton</div></div>
  </div>
  <table class="enl"><tr><td class="e1">Video comercial</td><td>{enl(a.video) if a.video else '<span class="chip pen">Enlace por completar</span>'}</td></tr>
  <tr><td class="e1">Código fuente</td><td>{enl(a.codigo)}</td></tr></table>
  <div class="lugar">PUNO – PERÚ · 2026</div>
</section>'''

CSS = """
@font-face{font-family:'DM Sans';src:url('assets/fonts/DMSans.ttf');font-weight:100 1000}
@font-face{font-family:'Plus Jakarta Sans';src:url('assets/fonts/PlusJakartaSans.ttf');font-weight:200 800}
@page{size:A4;margin:24mm 22mm 22mm;
  @top-left{content:"Veedor · Proyecto de la segunda unidad";font:600 8pt 'Plus Jakarta Sans';color:#5B6575;padding-bottom:3mm;border-bottom:.5mm solid #2457D6;vertical-align:bottom}
  @top-right{content:"Escuela Profesional de Ingeniería de Sistemas";white-space:nowrap;font:500 8pt 'DM Sans';color:#5B6575;padding-bottom:3mm;border-bottom:.5mm solid #2457D6;vertical-align:bottom}
  @bottom-left{content:"Universidad Nacional del Altiplano – Puno";white-space:nowrap;font:500 8pt 'DM Sans';color:#5B6575;padding-top:3mm;border-top:.3mm solid #C7D3EC;vertical-align:top}
  @bottom-right{content:"Página " counter(page);font:800 9pt 'Plus Jakarta Sans';color:#2457D6;padding-top:3mm;border-top:.3mm solid #C7D3EC;vertical-align:top}}
@page:first{margin:0;@top-left{content:none;border:0}@top-right{content:none;border:0}@bottom-left{content:none;border:0}@bottom-right{content:none;border:0}}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:400 10.5pt/1.5 'DM Sans','Segoe UI',sans-serif;color:#1F2937;text-align:left;font-variant-numeric:lining-nums;font-optical-sizing:auto}
h1,h2,.cap,figcaption,th,.ti,.caja b,.chip,.caratula{font-family:'Plus Jakarta Sans','DM Sans',sans-serif}
h1{font-size:19pt;font-weight:800;line-height:1.5;color:#0F2A6B;margin:10mm 0 4mm;padding-bottom:2.4mm;border-bottom:.4mm solid #C9D8FA;break-after:avoid}
h1 .num{display:inline-block;vertical-align:middle;min-width:11mm;height:11mm;line-height:11mm;text-align:center;border-radius:3mm;background:linear-gradient(135deg,#0F2A6B,#2457D6);color:#fff;font-size:15pt;font-weight:800;margin-right:3.5mm;padding:0 1.5mm}
h1.sin{margin-top:0;font-size:19pt}
h2{font-size:13pt;font-weight:800;line-height:1.5;color:#2457D6;margin:7mm 0 2.6mm;break-after:avoid}
h2::before{content:"";display:inline-block;width:2.6mm;height:2.6mm;border-radius:.8mm;background:#F08A24;margin-right:2.6mm;vertical-align:.1mm}
p{margin:0 0 3mm;line-height:1.5}
ul,ol{margin:0 0 3.4mm 6.5mm}li{margin-bottom:1.6mm;line-height:1.5;padding-left:1mm}
li::marker{color:#2457D6;font-weight:700}
b{font-weight:700;color:#14213D}
p.clave{font-size:9.5pt;color:#3B4A63;background:#F3F7FF;border-radius:3mm;padding:2.4mm 4mm}
code{font:9pt Consolas,monospace;background:#EAF0FF;color:#0F2A6B;padding:0 1.2mm;border-radius:1mm}
a{color:#2457D6;text-decoration:none;word-break:break-word}
a.xr{font-weight:700}
.cita{font-size:8.5pt;font-weight:700;vertical-align:.12em}.cita a{color:#2457D6}
figure{margin:4mm auto 5mm;break-inside:avoid;text-align:center}
figure svg{width:100%;height:auto;display:block}figure img{display:block;margin:0 auto;border-radius:3mm}
figcaption{font-size:8.8pt;line-height:1.5;color:#5B6575;margin-top:2mm;text-align:center}figcaption b{color:#0F2A6B}
.tabla{margin:3mm 0 5mm}.tabla.corta{break-inside:avoid}
.cap{font-size:8.8pt;line-height:1.5;color:#5B6575;margin-bottom:1.8mm;text-align:left;break-after:avoid}.cap b{color:#0F2A6B}
table{width:100%;border-collapse:separate;border-spacing:0;font-size:8.8pt;line-height:1.5;text-align:left;border-radius:3mm;overflow:hidden;border:.3mm solid #C9D8FA}
th{background:linear-gradient(135deg,#0F2A6B,#2457D6);color:#fff;padding:2.2mm 2.6mm;font-weight:700;text-align:left;font-size:8.8pt}
td{padding:2.2mm 2.6mm;border-top:.25mm solid #DCE6FA;vertical-align:top}
tbody tr:nth-child(even) td{background:#F5F8FF}
td.k{font-weight:700;color:#0F2A6B}
thead{display:table-header-group}tr{break-inside:avoid}
.chip{display:inline-block;padding:.4mm 2.4mm;border-radius:5mm;font-size:8pt;font-weight:700;white-space:nowrap;line-height:1.5}
.chip.ok{background:#DDF4EC;color:#0B7A5E}.chip.par{background:#FFEBCC;color:#A95A00}.chip.pen{background:#FDE2E0;color:#B3261E}
.caja{border-radius:3mm;padding:3mm 4.4mm;margin:3mm 0 5mm;font-size:9.8pt;line-height:1.5;break-inside:avoid}
.caja b{display:block;font-size:10pt;margin-bottom:.6mm}
.caja.info{background:#E8F0FF;border-left:1.8mm solid #2457D6}.caja.info b{color:#2457D6}
.caja.warn{background:#FFF1DE;border-left:1.8mm solid #F08A24}.caja.warn b{color:#B35F00}
.caja.ok{background:#E3F6F3;border-left:1.8mm solid #0E9F8E}.caja.ok b{color:#0A7A6D}
.ref{font-size:9.3pt;line-height:1.5;margin:0 0 2.4mm;padding-left:9mm;text-indent:-9mm;word-break:break-word}.ref .rn{display:inline-block;width:8mm;text-indent:0;font-weight:800;color:#2457D6}
/* portada */
.caratula{height:297mm;break-after:page;text-align:center;position:relative;overflow:hidden}
.banda{background:linear-gradient(135deg,#0A1F55 0%,#1B46B8 100%);color:#fff;padding:17mm 22mm 28mm;height:70mm}
.banda .uni{font-size:16pt;font-weight:800;letter-spacing:.2mm}.banda .fac{font-size:9.6pt;margin-top:2.4mm;color:#DCE6FF;font-weight:500}.banda .esc{font-size:10.4pt;margin-top:1mm;font-weight:700}
.escudo{width:44mm;height:44mm;border-radius:50%;background:#fff;margin:-22mm auto 0;display:flex;align-items:center;justify-content:center;box-shadow:0 1.2mm 4mm rgba(15,42,107,.28);border:1.2mm solid #F08A24;position:relative}
.escudo img{width:27mm}
.curso{font-size:8.6pt;font-weight:700;color:#5B6575;letter-spacing:.5mm;margin-top:9mm}
.tipo{font-size:11pt;font-weight:700;color:#F08A24;margin-top:3mm}
.titulo{font-size:62pt;font-weight:800;line-height:1.05;color:#0F2A6B;letter-spacing:-.6mm;margin-top:1mm}
.lema{font-size:13pt;font-weight:600;color:#1F2937;margin:1mm 26mm 0;line-height:1.35}
.tecnicas{margin:8mm 14mm 0;display:flex;flex-wrap:wrap;justify-content:center;gap:2mm}
.tecnicas span{background:#E8F0FF;color:#0F2A6B;font-size:8.6pt;font-weight:700;padding:1.2mm 3.4mm;border-radius:5mm}
.tecnicas span:nth-child(2){background:#E3F6F3;color:#0A7A6D}.tecnicas span:nth-child(3){background:#FFF1DE;color:#A95A00}.tecnicas span:nth-child(4){background:#F1E6FF;color:#5B2DA8}
.cols{display:flex;gap:5mm;margin:13mm 22mm 0;text-align:left}
.tarjeta{flex:1;background:#F5F8FF;border:.3mm solid #C9D8FA;border-radius:4mm;padding:4mm 5mm}.tarjeta:first-child{flex:.8}
.rot{font-size:7.6pt;font-weight:800;color:#2457D6;letter-spacing:.5mm;margin-bottom:1.6mm}.nom{font-size:10pt;font-weight:600;color:#1F2937;line-height:1.55}
table.enl{margin:11mm 22mm 0;width:calc(100% - 44mm);font-size:8.6pt;text-align:left}
table.enl td{padding:2mm 3mm}td.e1{background:#E8F0FF!important;font-weight:800;width:26%;color:#0F2A6B}
.lugar{position:absolute;left:0;right:0;bottom:0;background:#F08A24;color:#fff;font-weight:800;font-size:10pt;letter-spacing:.6mm;padding:4mm 0}
/* índices */
.indice{break-after:page}
.ti{display:flex;align-items:baseline;gap:2mm;padding:.7mm 0;font-size:9.6pt;line-height:1.3;color:#1F2937}
.ti .tt{flex:0 1 auto}.ti .dots{flex:1 1 8mm;border-bottom:.35mm dotted #9FB3DE;transform:translateY(-1mm);min-width:6mm}.ti .pg{font-weight:800;color:#2457D6;min-width:6mm;text-align:right}
.ti.n1{font-weight:800;color:#0F2A6B;margin-top:1.4mm}.ti.n2{padding-left:8mm;font-size:9pt}
"""

def armar_html(PAG):
    contenido()                     # primera pasada: registra los números de figuras, tablas y secciones
    cuerpo = contenido()            # segunda pasada: las referencias cruzadas ya conocen sus números
    cuerpo = cuerpo.replace("@@REFERENCIAS@@", referencias())
    indice = bloque_indice(PAG)
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Veedor · Informe del proyecto de la segunda unidad</title>'
            f'<style>{CSS}</style></head><body>{caratula()}{indice}{cuerpo}</body></html>')

# ------------------------------------------------------------------ imprimir y calcular páginas
import fitz  # noqa: E402
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def imprimir():
    pdf = AQUI / "Informe_Veedor.pdf"; pdf.unlink(missing_ok=True)
    perfil = Path(tempfile.gettempdir()) / "perfil_pdf_informe"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={perfil}", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", "--allow-file-access-from-files", "--virtual-time-budget=10000",
                    f"--print-to-pdf={pdf}", (AQUI / "Informe_Veedor.html").as_uri()], check=True)
    for _ in range(40):
        if pdf.exists() and pdf.stat().st_size > 1000: break
        time.sleep(0.5)
    return pdf

def nz(s): return re.sub(r"[^0-9a-záéíóúñü]", "", s.lower())

def paginas(pdf):
    doc = fitz.open(pdf); res = {}
    bloques = [[" ".join(b[4].split()) for b in p.get_text("blocks")] for p in doc]
    primero = next((i for i, bl in enumerate(bloques) if any(nz(b) == nz(TOC[0][1]) for b in bl)), 2)
    for _, t, ident in TOC:
        for i in range(primero, len(doc)):
            if any(nz(b) == nz(t) for b in bloques[i]): res[f"s:{ident}"] = i + 1; break
    for n, _, _ in FIGS:
        for i in range(primero, len(doc)):
            if any(re.match(rf"^Figura {n}\.", b) for b in bloques[i]): res[f"f:{n}"] = i + 1; break
    for n, _, _ in TABS:
        for i in range(primero, len(doc)):
            if any(re.match(rf"^Tabla {n}\.", b) for b in bloques[i]): res[f"t:{n}"] = i + 1; break
    return res, len(doc)

toc_json = AQUI / "toc.json"
PAG = json.loads(toc_json.read_text(encoding="utf-8")) if toc_json.exists() else {}
for intento in range(4):
    html = armar_html(PAG)
    (AQUI / "Informe_Veedor.html").write_text(html, encoding="utf-8")
    pdf = imprimir()
    nuevo, n = paginas(pdf)
    if nuevo == PAG: break
    PAG = nuevo
    toc_json.write_text(json.dumps(PAG, ensure_ascii=False, indent=1), encoding="utf-8")
total = len(TOC) + len(FIGS) + len(TABS)
print(f"páginas: {n} | entradas con página: {len(PAG)}/{total} | pasadas: {intento + 1}")

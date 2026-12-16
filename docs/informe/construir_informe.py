"""Construye docs/informe/Informe_Veedor.html (formato UNAP, igual que los informes anteriores del curso) y lo imprime a PDF con Chrome.
Uso: python construir_informe.py [--video URL] [--codigo URL]
El contenido (índice con páginas) se calcula en dos pasadas: se imprime, se buscan los títulos en el PDF y se vuelve a imprimir."""
import argparse, base64, json, re, subprocess, sys, tempfile, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--video", default="")
ap.add_argument("--codigo", default="https://github.com/Abondanshieri/Proyecto-U2-VisionIntegrada")
a = ap.parse_args()
NAVY, AZUL, NARANJA, GRIS, CLARO = "#1F3A6E", "#2E5C9A", "#F08A24", "#667085", "#EEF2F7"

# ------------------------------------------------------------------ utilidades de redacción
def md(t):
    if t.startswith("<"): return t  # ya es HTML
    t = t.replace("&", "&amp;").replace("<", "&lt;")
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    return t

def P(t): return f"<p>{md(t)}</p>"
def UL(items): return "<ul>" + "".join(f"<li>{md(i)}</li>" for i in items) + "</ul>"
def OL(items): return "<ol>" + "".join(f"<li>{md(i)}</li>" for i in items) + "</ol>"

TOC = []
def H1(t): TOC.append((1, t)); return f'<h1 id="s{len(TOC)}">{md(t)}</h1>'
def H2(t): TOC.append((2, t)); return f'<h2 id="s{len(TOC)}">{md(t)}</h2>'

nT = nF = 0
def T(cabecera, filas, anchos, cap, claro0=False):
    global nT; nT += 1
    th = "".join(f'<th style="width:{w}%">{md(c)}</th>' for c, w in zip(cabecera, anchos))
    tr = "".join("<tr>" + "".join(f'<td class="{"k" if (j == 0 and claro0) else ""}">{md(str(c))}</td>' for j, c in enumerate(f)) + "</tr>" for f in filas)
    return f'<div class="tabla{" corta" if len(filas) <= 7 else ""}"><div class="cap"><b>Tabla {nT}.</b> {md(cap)}</div><table><tr>{th}</tr>{tr}</table></div>'

def F(svg, cap, ancho="100%"):
    global nF; nF += 1
    return f'<figure style="width:{ancho}">{svg}<figcaption><b>Figura {nF}.</b> {md(cap)}</figcaption></figure>'

def CAJA(titulo, texto, color=AZUL):
    return f'<div class="caja" style="border-color:{color}"><b style="color:{color}">{titulo}</b> {md(texto)}</div>'

# ------------------------------------------------------------------ figuras (SVG)
def caja_svg(x, y, w, h, lineas, fill="#fff", stroke=AZUL, color="#1F2937", size=11.5, bold=False):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
    n = len(lineas); y0 = y + h / 2 - (n - 1) * size * 0.62 + size * 0.35
    for i, l in enumerate(lineas):
        peso = "700" if (bold or i == 0 and n > 1) else "400"
        s += f'<text x="{x + w / 2}" y="{y0 + i * size * 1.25:.1f}" text-anchor="middle" font-size="{size}" font-weight="{peso}" fill="{color}">{l}</text>'
    return s

FLECHA = '<defs><marker id="f" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#475467"/></marker></defs>'
def flecha(x1, y1, x2, y2): return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#475467" stroke-width="1.5" marker-end="url(#f)"/>'
SVG = lambda w, h, cuerpo: f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">{FLECHA}{cuerpo}</svg>'

fig_flujo = SVG(720, 128,
    caja_svg(6, 14, 214, 98, ["1 · Inscripción", "Con el celular: código QR,", "código de matrícula,", "consentimiento y 3 posturas"], "#EEF2F7", AZUL) +
    caja_svg(253, 14, 214, 98, ["2 · Examen", "Cámara fija: cada asiento", "queda con su dueño y el", "programa avisa lo que cambia"], "#EEF2F7", AZUL) +
    caja_svg(500, 14, 214, 98, ["3 · Ronda", "El vigilante, con su celular,", "va a comprobar de cerca", "cada aviso"], "#FFF3E0", NARANJA) +
    flecha(222, 63, 250, 63) + flecha(469, 63, 497, 63))

fig_arq = SVG(720, 400,
    caja_svg(8, 128, 118, 76, ["Cámara fija", "iPhone en 4K", "(respaldo: webcam)"], "#EEF2F7") +
    f'<rect x="150" y="14" width="400" height="312" rx="12" fill="#F7F9FC" stroke="{NAVY}" stroke-width="1.6"/>' +
    f'<text x="350" y="36" text-anchor="middle" font-size="12.5" font-weight="700" fill="{NAVY}">Programa del examen · laptop sin tarjeta de video</text>' +
    caja_svg(166, 52, 176, 44, ["Lectura de video"], "#fff") +
    caja_svg(166, 106, 176, 52, ["Rostros", "YuNet + SFace"], "#fff") +
    caja_svg(166, 168, 176, 52, ["Objetos y seguimiento", "YOLO11 + ByteTrack"], "#fff") +
    caja_svg(166, 230, 176, 82, ["Segunda mirada", "en recortes alrededor", "de cada rostro: YOLO11", "y YOLOv8 (audífonos)"], "#fff") +
    caja_svg(372, 96, 164, 112, ["Reglas del examen", "asientos con dueño,", "alertas, señales de", "conducta y verificación"], "#E8F0FB", NAVY, bold=False) +
    caja_svg(372, 226, 164, 86, ["Ronda", "recorrido: sensores del", "celular + odometría", "visual"], "#FFF3E0", NARANJA) +
    caja_svg(578, 128, 134, 76, ["Pizarra", "ViewBoard", "(panel del examen)"], "#EEF2F7") +
    caja_svg(318, 352, 232, 40, ["Celular del vigilante (cámara y sensores)"], "#FFF3E0", NARANJA, size=11) +
    flecha(128, 166, 148, 166) + flecha(254, 96, 254, 105) + flecha(254, 158, 254, 167) + flecha(254, 220, 254, 229) +
    flecha(342, 74, 370, 130) + flecha(342, 132, 370, 148) + flecha(342, 194, 370, 170) + flecha(342, 270, 370, 190) +
    flecha(552, 166, 576, 166) + flecha(454, 210, 454, 224) + flecha(454, 350, 454, 314) +
    '<text x="460" y="340" font-size="9.5" fill="#667085" text-anchor="start">WebSocket</text>')

fig_tiempo = SVG(720, 150,
    f'<line x1="30" y1="70" x2="690" y2="70" stroke="{NAVY}" stroke-width="3"/>' +
    "".join(f'<circle cx="{x}" cy="70" r="8" fill="{c}" stroke="#fff" stroke-width="2"/>' for x, c in [(60, AZUL), (200, AZUL), (355, AZUL), (510, NARANJA), (660, NAVY)]) +
    "".join(f'<text x="{x}" y="{y}" text-anchor="middle" font-size="10.5" font-weight="700" fill="{NAVY}">{t}</text>' for x, y, t in [(60, 50, "24/11"), (200, 50, "14/12"), (355, 50, "15/12"), (510, 50, "15 y 16/12"), (660, 50, "16/12")]) +
    "".join(f'<text x="{x}" y="{y + i * 13}" text-anchor="middle" font-size="10" fill="#1F2937">{l}</text>' for x, y, ls in [
        (60, 100, ["Línea base y", "esqueleto del", "programa"]), (200, 100, ["Idea elegida,", "registro por QR,", "pantalla"]),
        (355, 100, ["Ronda, cámara", "iPhone, fiabilidad", "del reconocimiento"]), (510, 100, ["Segunda mirada,", "aparatos, conducta,", "verificación"]),
        (660, 100, ["Ensayo y", "exposición"])] for i, l in enumerate(ls)))

def barras(filas, ancho_max, unidad, tope, color=AZUL, h=26, etiqueta=170):
    out = ""; y = 8
    for nombre, valor, texto, col in filas:
        w = ancho_max * valor / tope
        out += f'<text x="{etiqueta - 8}" y="{y + h * 0.66}" text-anchor="end" font-size="11" fill="#1F2937">{nombre}</text>'
        out += f'<rect x="{etiqueta}" y="{y}" width="{max(w, 2):.1f}" height="{h - 6}" rx="4" fill="{col or color}"/>'
        out += f'<text x="{etiqueta + w + 8:.1f}" y="{y + h * 0.66}" font-size="11" font-weight="700" fill="{NAVY}">{texto}</text>'
        y += h + 6
    return out, y

c1, h1 = barras([("Detección normal", 74, "74 %", None), ("Con segunda mirada", 86, "86 %", NARANJA)], 330, "%", 100)
fig_cel = SVG(640, h1 + 4, c1)
c2, h2_ = barras([("Webcam de la laptop", 1.3, "≈ 1,3 m", "#98A2B3"), ("iPhone 4K, lente normal", 9, "8 a 10 m", AZUL)], 330, "m", 10)
fig_alc = SVG(640, h2_ + 4, c2)
c3, h3 = barras([("Aula con PC y pantalla propias", 1062, "S/. 1 062", AZUL), ("Aula con PC nueva", 4261, "S/. 4 261", NARANJA)], 330, "S/.", 4261)
fig_cost = SVG(640, h3 + 4, c3)

# ------------------------------------------------------------------ contenido
cuerpo = []
add = cuerpo.append

add(H1("1. Resumen"))
add(P("Este informe presenta **Veedor**, un programa de visión artificial que apoya el control de exámenes presenciales mientras ocurren. El problema que aborda es que el control habitual se hace una sola vez, en la puerta del aula; una vez adentro, nadie vuelve a comprobar que cada persona sigue siendo quien dice ser ni que no haya sacado un aparato, y revisar asiento por asiento durante todo el examen no escala con el número de postulantes."))
add(P("Veedor integra las cuatro técnicas de la unidad. La **detección de objetos** encuentra personas, celulares, laptops y audífonos. El **seguimiento** mantiene la identidad de cada persona y de cada objeto entre cuadros. El **reconocimiento facial** identifica a cada alumno inscrito y fija quién ocupa cada asiento al iniciar el examen. La **odometría visual**, junto con los sensores de un celular, traza el recorrido de un vigilante que verifica de cerca los avisos. El sistema corre en una laptop sin tarjeta de video, con una cámara fija (un iPhone en 4K) y una pantalla interactiva, y se demostró en vivo el 16 de diciembre de 2026."))
add(P("Las mediciones son preliminares y se hicieron con pocas personas. El análisis de factibilidad concluye que el sistema es viable técnica y operativamente, y que el costo de hardware por aula es del orden de **S/. 1 062** si se aprovechan la computadora y la pantalla existentes, con la licencia del detector de objetos como punto pendiente de cotización."))
add('<p class="clave"><b>Palabras clave:</b> visión artificial, reconocimiento facial, detección de objetos, seguimiento, odometría visual, control de exámenes.</p>')

add(H1("2. Introducción"))
add(H2("2.1 Contexto y problema"))
add(P("En los exámenes de admisión y de ingreso, la seguridad se concentra en la puerta: se verifica el documento, se pasa por el detector de metales y se retira el celular. Ese control es necesario y está bien establecido. Sin embargo, la prensa peruana ha informado de suplantadores detenidos en la Universidad Nacional Mayor de San Marcos (2022) y en la Universidad Nacional de San Agustín de Arequipa (2025), y de postulantes con celulares ocultos en Ica; además, algunas universidades han incorporado cámaras en las aulas, como la Universidad Nacional de Ingeniería en 2026."))
add(P("No se encontró una fuente que documente cambios de persona *después* del control de la puerta. Por ello el problema se plantea como un **riesgo posible** y no como un hecho frecuente: el control ocurre una vez, mientras que el examen dura horas."))
add(H2("2.2 Objetivos"))
add(P("**Objetivo general.** Desarrollar y demostrar un programa que integre detección de objetos, seguimiento, odometría visual y reconocimiento facial para apoyar el control continuo de un examen presencial."))
add(UL(["Inscribir a los alumnos con su propio celular, de forma rápida y sin guardar sus fotos.",
        "Fijar al iniciar el examen quién ocupa cada asiento y avisar cuando algo cambia.",
        "Detectar aparatos prohibidos (celular, laptop, audífonos) a la vista.",
        "Permitir que un vigilante verifique de cerca cada aviso, de modo que la decisión final sea siempre de una persona.",
        "Evaluar la factibilidad técnica, operativa y económica de llevarlo a producción."]))
add(H2("2.3 Alcance y límites"))
add(P("Veedor **avisa y ayuda a verificar; no sanciona**. Se probó con los integrantes del equipo y con los compañeros presentes en el aula, no con un salón completo de postulantes. No se reentrenó ningún modelo con fotos propias: se usaron modelos ya entrenados y se evaluaron con datos del equipo. Los audífonos y las señales de conducta están implementados pero no se validaron con suficientes personas."))

add(H1("3. Descripción de la solución"))
add(H2("3.1 Funcionamiento general"))
add(P("El uso de Veedor tiene tres momentos (Figura 1). En la **inscripción**, cada alumno escanea un código QR, escribe su código de matrícula de seis números, acepta el consentimiento y mira a la cámara de su celular; luego gira un poco la cabeza a cada lado para que el programa lo conozca desde varios ángulos. Al terminar, el programa conserva una huella numérica del rostro y descarta las fotos. En el **examen**, una cámara fija mira los asientos; al pulsar «Iniciar examen» se fija quién ocupa cada asiento, y desde ese momento el programa avisa si aparece una persona no inscrita, si alguien ocupa otro asiento, o si se ve un celular o una laptop. En la **ronda**, un vigilante recorre el salón con su celular; la pizarra le indica qué avisos están por verificar y, al apuntar al rostro desde menos de un metro, el celular compara contra el titular esperado y resuelve el aviso como falsa alarma o confirmado."))
add(F(fig_flujo, "Momentos de uso de Veedor."))
add(F(f'<img src="figuras/pantallas_celular.png" style="width:100%">', "Pantallas del celular: inscripción (inicio y guía de postura) e inicio de la ronda. No se incluyen capturas de la pizarra con personas, para no exponer datos biométricos de terceros.", "92%"))

add(H2("3.2 Arquitectura e integración de las cuatro técnicas"))
add(P("El programa se organiza en hilos independientes que comparten el último cuadro de video (Figura 3): uno lee la cámara, otro busca y reconoce rostros, otro detecta y sigue objetos, y otro realiza una segunda mirada en recortes alrededor de cada rostro, donde un celular lejano se ve más grande. Un motor de reglas, sin dependencias de cámara ni de modelos, recibe esos resultados y decide las alertas. La ronda se comunica con el programa por una única conexión WebSocket, que viaja por un túnel público (ngrok); se eligió una conexión única porque el plan gratuito del túnel limita las peticiones mensuales."))
add(F(fig_arq, "Arquitectura de Veedor. Las flechas indican el sentido de los datos.", "96%"))
add(T(["Técnica del curso", "Qué resuelve en Veedor", "Herramienta"], [
    ["Detección de objetos", "Encuentra personas, celulares, laptops, audífonos y tabletas.", "YOLO11 «nano» (COCO) y YOLOv8 «nano» (Open Images)"],
    ["Seguimiento", "Mantiene la identidad de cada persona y objeto entre cuadros.", "ByteTrack (incluido en Ultralytics)"],
    ["Reconocimiento facial", "Dice quién es cada rostro y fija el titular de cada asiento.", "YuNet (detección) y SFace (huella de 128 números)"],
    ["Odometría visual", "Sigue el movimiento de la cámara del vigilante; los metros se obtienen de los sensores del celular.", "Implementación propia: puntos de Shi-Tomasi, flujo óptico de Lucas-Kanade y matriz esencial"],
], [20, 46, 34], "Cómo se integran las cuatro técnicas.", claro0=True))

add(H2("3.3 Modelos, datos y procesamiento de imágenes"))
add(P("Todos los modelos son **preentrenados** y corren en CPU mediante ONNX Runtime. Los pesos de YOLO se exportaron a formato ONNX, lo que duplicó la velocidad medida (16 contra 32 ms por imagen a 320 píxeles). Se descartó el modelo mediano (YOLO11 «s») porque resultó 2,6 veces más lento que el «nano» (88 contra 36 ms por imagen a 640 píxeles) en la laptop de desarrollo, un HP 15 con procesador Ryzen 7 7730U y 15 GB de RAM, sin tarjeta de video."))
add(T(["Modelo", "Origen y datos de entrenamiento", "Función", "Tamaño"], [
    ["YOLO11 «nano»", "Ultralytics; colección COCO (80 clases)", "Personas, celulares y laptops, en la imagen completa y en recortes", "10,7 MB (ONNX)"],
    ["YOLOv8 «nano» Open Images", "Ultralytics; Open Images V7 (601 clases)", "Audífonos y tabletas, solo alrededor de la cabeza", "14,2 MB (ONNX)"],
    ["YuNet", "OpenCV Zoo", "Caja del rostro y 5 puntos: ojos, nariz y comisuras", "0,2 MB"],
    ["SFace", "OpenCV Zoo", "Huella del rostro de 128 números", "38,7 MB"],
], [20, 31, 33, 16], "Modelos utilizados.", claro0=True))
add(P("**Datos propios y procesamiento.** El conjunto de datos propio está formado por las huellas de los alumnos inscritos y por las mediciones hechas en el aula. En la inscripción se toman cinco imágenes de frente y tres de cada lado; el servidor conserva las tres más nítidas de frente y las dos más nítidas de cada lado. De cada toma se calculan cinco huellas (la original y cuatro copias reducidas a rostros de 36, 48, 64 y 90 píxeles) para reconocer a distancia, de modo que cada persona queda con 35 huellas. En el examen, cada asiento promedia sus cinco mejores tomas según su nitidez (varianza del laplaciano), una toma muy borrosa no puede acusar a nadie, y a los rostros menores de 56 píxeles se les amplía el recorte al doble con interpolación Lanczos antes de reconocerlos. Una huella se acepta si su parecido con el inscrito supera 0,363, el umbral recomendado para SFace, y además supera en al menos 0,08 al segundo candidato."))
add(CAJA("Limitación declarada.", "No se reentrenó ni se ajustó ningún modelo con fotos propias del aula. La calibración del umbral de reconocimiento se hizo con cuatro personas y es un trabajo pendiente (sección 8)."))

add(H2("3.4 Reglas del examen y verificación"))
add(P("Los asientos no están predefinidos: cada rostro visto crea un lugar y, al iniciar el examen, se fija su titular. Las alertas se dividen en rojas (acusan un hecho concreto) y ámbar (son una señal para que alguien vaya a mirar)."))
add(T(["Alerta", "Condición", "Color"], [
    ["Persona no registrada", "Rostro de frente, de 50 píxeles o más y nítido, que no coincide con nadie durante 4 segundos.", "Roja"],
    ["Otra persona en este sitio / Cambio de sitio", "El asiento pasa a ser ocupado por otra persona inscrita o por quien ya tenía otro asiento.", "Roja"],
    ["Llegó después del inicio", "Una persona aparece después de pulsar «Iniciar examen».", "Roja"],
    ["Celular / Laptop", "Visto dos veces en 3 segundos cerca de un asiento.", "Roja"],
    ["Audífonos", "Visto dos veces en 12 segundos alrededor de la cabeza.", "Roja"],
    ["Mira a los lados con frecuencia", "Ocho giros sostenidos de la cabeza en un minuto.", "Ámbar"],
    ["Se mueve mucho", "Movimiento del rostro de 0,6 anchos de cara por segundo, sostenido.", "Ámbar"],
], [29, 61, 10], "Alertas del programa.", claro0=True))
add(P("Cuando una alerta compromete la identidad de alguien queda «por verificar». El vigilante la elige en su celular y apunta al rostro desde menos de un metro; el programa exige tres lecturas claras e iguales antes de dar un veredicto y resuelve la alerta como **falsa alarma** (era el titular, o sí está inscrito) o **confirmada** (otra persona, o nadie inscrito). La foto de cerca reemplaza a la de la cámara fija como evidencia. Las señales de conducta no se resuelven por rostro: el vigilante las observa y decide con dos botones."))

add(H1("4. Proceso de desarrollo"))
add(H2("4.1 Cronología"))
add(F(fig_tiempo, "Etapas del desarrollo."))
add(T(["Fecha", "Etapa", "Resultado"], [
    ["24/11", "Línea base y esqueleto", "Se midió el rendimiento de YOLO en la laptop (36 ms a 640 px el modelo «nano») y se construyó el pipeline que integra detección, seguimiento, rostros y odometría visual: 23,6 cuadros por segundo con video sintético."],
    ["14/12", "Elección del problema y diseño", "Se eligió el control de exámenes. Diseño con asientos libres que se fijan al iniciar. Registro por enlace (código de matrícula y una mirada) y primera pantalla del examen."],
    ["15/12", "Ronda y cámara fija", "Ronda del vigilante con sensores del celular; el iPhone como cámara fija a 4K; cierre limpio y cámara de respaldo; registro con tres posturas y reconocimiento con margen entre candidatos tras una falsa identificación."],
    ["15 y 16/12", "Detección ampliada", "Segunda mirada en recortes, laptop y audífonos, señales de conducta y verificación dirigida de las alertas por la ronda."],
    ["16/12", "Ensayo y exposición", "Guía de exposición, verificación automática de todo el sistema (11 revisiones), video comercial y exposición en vivo."],
], [11, 23, 66], "Cronología del desarrollo.", claro0=True))
add(H2("4.2 Decisiones de diseño y problemas resueltos"))
add(P("La mayor parte del aprendizaje del proyecto vino de problemas encontrados al probar. La Tabla 5 resume los más importantes."))
add(T(["Problema encontrado", "Causa", "Solución adoptada"], [
    ["La odometría visual dibujaba un garabato, no el recorrido.", "Con una sola cámara no hay escala: el movimiento de cada cuadro sale de largo unitario.", "Los metros se obtienen de los pasos y la brújula del celular; la cámara confirma que hay movimiento y la odometría queda de respaldo."],
    ["`recoverPose` de OpenCV 5 daba soluciones erróneas.", "Con poca distancia entre cuadros descarta la solución correcta.", "Prueba de quiralidad propia con las cuatro soluciones de la matriz esencial."],
    ["La búsqueda de rostros iba lenta (2,8 pasadas por segundo).", "La sesión de ONNX Runtime que crea Ultralytics deja hilos girando.", "Se desactiva la espera activa: 6,3 pasadas por segundo."],
    ["La webcam de la laptop no reconocía a más de 1,3 m.", "Su resolución máxima es 1280×720.", "El alcance depende de la resolución, no del lente: se usó un iPhone en 4K (reconocimiento a 8 o 10 m)."],
    ["La app del iPhone se colgaba y el video se congelaba.", "Solo atiende a un cliente y se traba con conexiones que no piden video.", "Lector propio con reconexión, cierre limpio del programa y aviso en pantalla si la cámara se calla; cámara de respaldo automática."],
    ["A un compañero se le asignó el código de otro.", "Dos personas distintas llegan a parecerse hasta 0,55, sobre el umbral de 0,363.", "Exigir ventaja de 0,08 sobre el segundo candidato, registrar tres posturas, no acusar ante la duda y verificar de cerca con la ronda."],
    ["El plan gratuito del túnel (ngrok) se agotaría.", "Admite 20 000 peticiones al mes y un cuadro por petición las excede.", "Todos los cuadros viajan por una sola conexión WebSocket."],
    ["La red de la universidad no dejaba ver el iPhone.", "Aísla a los equipos entre sí.", "La laptop se conecta al punto de acceso del propio iPhone."],
], [28, 33, 39], "Problemas resueltos durante el desarrollo.", claro0=True))

add(H1("5. Pruebas y resultados"))
add(H2("5.1 Resultados medidos"))
add(P("Todas las cifras provienen de pruebas cortas hechas con pocas personas; deben leerse como **preliminares**."))
add(T(["Prueba", "Condiciones", "Resultado"], [
    ["Velocidad", "Laptop sin tarjeta de video, webcam", "30 cuadros por segundo; unas 5 revisiones de rostros y 5 de objetos por segundo."],
    ["Velocidad con cámara 4K", "iPhone por su punto de acceso", "8 a 9 cuadros por segundo, 1 a 5 revisiones de rostros por segundo."],
    ["Alcance de la webcam", "Una persona a distintas distancias", "Reconoce hasta unos 1,3 m."],
    ["Alcance del iPhone", "4K, lente normal, 6 a 8 personas sentadas, 25 s", "Rostros de 53 a 72 px reconocidos a 8 o 10 m."],
    ["Detección de celular", "Una persona a 1 m, webcam, 20 s", "74 % de los cuadros con la detección normal; 86 % sumando la segunda mirada. Sin celular: 0 falsas alarmas en 63 cuadros."],
    ["Parecido entre personas distintas", "Huellas de cuatro inscritos", "Hasta 0,55, con umbral de 0,363."],
    ["Pruebas automáticas", "Código completo", "184 pruebas en verde."],
], [24, 31, 45], "Resultados de las pruebas.", claro0=True))
add(F(fig_cel, "Detección de un celular a 1 m (porcentaje de cuadros con el celular detectado)."))
add(F(fig_alc, "Alcance de reconocimiento según la cámara (metros)."))
add(H2("5.2 Lo observado en la exposición y sus causas"))
add(P("En la exposición del 16 de diciembre el programa funcionó en vivo, pero **no detectó todos los celulares y no se activó la señal de movimiento sospechoso**. Revisando el código, se identificaron causas concretas:"))
add(UL(["**Celulares.** Con muchos rostros a la vista, la segunda mirada revisa seis zonas por pasada, a cerca de una pasada por segundo; cada persona se revisa solo cada dos o tres segundos, pero la alerta exige verlo dos veces en tres segundos, por lo que casi nunca coinciden. A 8 o 10 m, además, el celular mide unos 25 a 35 píxeles, y la pasada completa casi no lo ve.",
        "**Movimiento.** Con la cámara en 4K el programa procesa de 1 a 3 rostros por segundo y un giro de cabeza dura cerca de un segundo; la regla pide dos lecturas seguidas de lado, y casi nunca se cumplen. Además, el umbral de ocho giros por minuto no se validó con personas."]))
add(P("**Mejoras identificadas** (aún no implementadas ni probadas): ampliar a unos diez segundos la ventana de los aparatos vistos en recortes y revisar más zonas por pasada; contar un giro con una sola lectura cuando las lecturas van espaciadas; y calcular los umbrales según la velocidad real de procesamiento."))

add(H1("6. Análisis de factibilidad"))
add(H2("6.1 Factibilidad técnica"))
add(P("El sistema funciona hoy con equipos comunes: una computadora de ocho núcleos sin tarjeta de video, una cámara fija y una pantalla. La evidencia a favor es el rendimiento medido (30 cuadros por segundo con webcam; reconocimiento a 8 o 10 m con cámara 4K) y las 184 pruebas automáticas. Los riesgos técnicos identificados son:"))
add(UL(["**Alcance:** depende de la resolución de la cámara; un salón grande necesita varias cámaras por zonas.",
        "**Red:** las redes institucionales pueden aislar los equipos; en producción se recomienda cámara con cable de red.",
        "**Fiabilidad:** el reconocimiento puede confundir a personas parecidas; por eso el diseño nunca decide solo y verifica de cerca.",
        "**Licencia:** el detector YOLO usa la licencia AGPL-3.0 (sección 6.3)."]))
add(H2("6.2 Factibilidad operativa"))
add(P("**Procedimiento.** Antes del examen se inscribe a los alumnos con el código QR (una vez); se coloca la cámara y se inicia el programa. Durante el examen participan dos personas: una atiende la pantalla y un vigilante recorre el salón con su celular. Al terminar, se borran las huellas. No requiere equipos especiales de los alumnos: solo su celular al inscribirse."))
add(P("**Capacitación.** El manejo se resume en dos pantallas (el panel y la ronda). La guía de operación y la verificación automática (`verificar.py`) revisan en un comando si todo está listo antes del examen."))
add(P("**Privacidad.** Los rostros son datos sensibles según la Ley N.º 29733, de Protección de Datos Personales, y su reglamento. Veedor pide consentimiento expreso en la inscripción, guarda solo huellas numéricas y no fotos, mantiene los datos en la propia computadora (no en la nube) y los borra al terminar. Las imágenes de la inscripción cruzan un túnel de internet hasta la computadora, sin almacenarse en ese trayecto."))
add(P("**Responsabilidad.** El programa no sanciona. Una alerta puede ser falsa; por eso existe la verificación de cerca, y quien decide es siempre una persona."))
add(H2("6.3 Factibilidad económica"))
add(P("Se estimó el costo de implementar Veedor en un aula con precios de referencia de tiendas peruanas en línea (diciembre de 2026), que pueden variar. Las líneas marcadas como *supuesto* son estimaciones del equipo por validar con cotizaciones."))
add(T(["Concepto (por aula)", "Costo (S/.)", "Origen"], [
    ["Cámara fija 4K (8 MP) con alimentación por cable de red", "545", "Tiendas peruanas (Hikvision de 8 MP)"],
    ["Switch de 5 puertos con alimentación PoE", "167", "Falabella (TP-Link LS105GP)"],
    ["Cable de red y soporte", "150", "Supuesto"],
    ["Instalación y configuración (4 horas a S/. 50)", "200", "Supuesto"],
    ["**Subtotal con computadora y pantalla existentes**", "**1 062**", ""],
    ["Mini PC (Ryzen 7, 16 GB, 1 TB), solo si el aula no tiene computadora", "3 199", "Mercado Libre (Geekom A8)"],
    ["**Total con computadora nueva**", "**4 261**", ""],
    ["Licencia empresarial del detector (Ultralytics)", "A cotizar", "Precio no público"],
    ["Soporte y actualizaciones", "A cotizar", ""],
], [58, 14, 28], "Costo de implementación por aula.", claro0=False))
add(F(fig_cost, "Inversión por aula (soles)."))
add(P("**Escenario de 10 aulas.** La inversión sería de S/. 10 620 si se usan las computadoras y pantallas existentes, y de S/. 42 610 si hay que comprar una computadora por aula, sin contar la licencia del detector ni el soporte."))
add(P("**Modelo de negocio propuesto.** Instalación inicial más suscripción anual de soporte y actualizaciones, por universidad o por aula. Como ejemplo hipotético y solo ilustrativo, con una suscripción de S/. 1 200 por aula al año, la inversión de S/. 1 062 se recuperaría en unos 11 meses, y la de S/. 4 261 en unos 3,6 años; esto muestra que la viabilidad económica depende de aprovechar la computadora existente. No se cuantificaron beneficios como la reducción de vigilantes, porque no se midieron."))
add(CAJA("Licencia.", "Los modelos de rostros (YuNet y SFace) son de código abierto. YOLO se distribuye bajo AGPL-3.0: para ofrecer Veedor como producto cerrado hace falta una licencia empresarial de Ultralytics, o reemplazar el detector por uno de licencia permisiva. Es el principal punto pendiente de la factibilidad económica y legal.", NARANJA))

add(H1("7. Video comercial y código fuente"))
add(P("El video comercial dura 37 segundos; el original está en 1920×1080 a 30 cuadros por segundo y la copia enlazada, más liviana, en 1280×720. Tiene narración con voz sintética neuronal y música de acompañamiento. Cuenta el problema (el control se hace una vez, en la puerta), por qué revisar asiento por asiento sería eterno, y cómo Veedor lo hace por cámaras en el techo y por zonas. Se trata de una **animación ilustrativa del concepto**, no de una grabación del programa; el funcionamiento real se mostró en vivo en la exposición."))
add(T(["Entregable", "Enlace"], [
    ["Video comercial", a.video or '<span class="pend">Enlace por completar antes de entregar</span>'],
    ["Código fuente", a.codigo],
], [24, 76], "Enlaces de los entregables.", claro0=True))

add(H1("8. Conclusiones y recomendaciones"))
add(H2("8.1 Conclusiones"))
add(OL(["Se logró integrar la detección de objetos, el seguimiento, el reconocimiento facial y la odometría visual en un solo programa que corre en una laptop sin tarjeta de video y se demostró en vivo.",
        "El alcance de reconocimiento depende de la **resolución** de la cámara más que del lente: con 4K se reconoció a 8 o 10 m, contra 1,3 m de la webcam.",
        "El reconocimiento facial puede confundir a personas parecidas. El diseño con margen entre candidatos, el estado «dudoso» y la verificación de cerca de la ronda reduce el riesgo de acusar a la persona equivocada.",
        "El sistema es técnica y operativamente viable. Económicamente es accesible (alrededor de S/. 1 062 por aula si se usan los equipos existentes), con la licencia del detector pendiente de cotización.",
        "La detección de celulares y las señales de conducta quedaron por debajo de lo esperado en la exposición; las causas están identificadas y son corregibles."]))
add(H2("8.2 Recomendaciones"))
add(OL(["Reunir fotos del aula, etiquetarlas y reentrenar o ajustar el detector (dataset propio y fine-tuning en la nube) para mejorar con celulares pequeños y lejanos.",
        "Implementar y validar las mejoras de la sección 5.2 (ventana de aparatos, conteo de giros y umbrales según la velocidad real).",
        "Calibrar el umbral de reconocimiento con más personas, incluyendo personas no inscritas.",
        "Probar con un salón completo y con varias cámaras por zonas.",
        "Resolver la licencia del detector antes de cualquier uso comercial.",
        "Hacer un piloto con consentimiento informado y medir el efecto real sobre el tiempo de vigilancia."]))

add(H1("9. Referencias"))
refs = [
 "Jocher, G. y Qiu, J. (2024). *Ultralytics YOLO11*. https://github.com/ultralytics/ultralytics (licencia AGPL-3.0; https://www.ultralytics.com/licensing).",
 "Wu, W., Peng, H. y Yu, S. (2023). YuNet: A Tiny Millisecond-level Face Detector. *Machine Intelligence Research*, 20, 656-665.",
 "Zhong, Y., Deng, W., Hu, J., Zhao, D., Li, X. y Wen, D. (2021). SFace: Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition. *IEEE Transactions on Image Processing*, 30, 2587-2598.",
 "Zhang, Y. et al. (2022). ByteTrack: Multi-Object Tracking by Associating Every Detection Box. *ECCV 2022*.",
 "Lin, T.-Y. et al. (2014). Microsoft COCO: Common Objects in Context. *ECCV 2014*.",
 "Kuznetsova, A. et al. (2020). The Open Images Dataset V4. *International Journal of Computer Vision*, 128, 1956-1981.",
 "Shi, J. y Tomasi, C. (1994). Good Features to Track. *CVPR 1994*.  Lucas, B. y Kanade, T. (1981). An Iterative Image Registration Technique with an Application to Stereo Vision. *IJCAI 1981*.",
 "Nistér, D. (2004). An Efficient Solution to the Five-Point Relative Pose Problem. *IEEE TPAMI*, 26(6), 756-770.",
 "OpenCV Zoo. Modelos YuNet y SFace. https://github.com/opencv/opencv_zoo",
 "Congreso de la República del Perú (2011). *Ley N.º 29733, Ley de Protección de Datos Personales*, y su reglamento (D. S. N.º 016-2024-JUS).",
 "Notas de prensa consultadas: El Popular (2022), suplantadores en la UNMSM; La República (2025), suplantación en la UNSA de Arequipa; Correo (Ica), postulantes con celulares; La República (febrero de 2026), cámaras en el examen de la UNI.",
 "Precios de referencia (diciembre de 2026): Panacompu (panacompu.com/peru) y Arteus (arteus.pe), cámaras Hikvision; Falabella Perú, switch TP-Link LS105GP; Mercado Libre Perú, mini PC Geekom A8.",
 "Universidad Nacional del Altiplano de Puno (2026). *Indicaciones del proyecto de la segunda unidad*. Curso de Visión Artificial.",
]
add("".join(f'<p class="ref">{md(r)}</p>' for r in refs))

add(H1("Anexo A. Estructura del código"))
add(P("El código fuente tiene unas 2 400 líneas de Python en el programa, 1 000 de páginas web, 900 de scripts de apoyo y 2 100 de pruebas (184 pruebas automáticas)."))
add(T(["Módulo", "Responsabilidad"], [
    ["`examen.py`", "Reglas del examen: asientos, alertas, señales de conducta y verificación; no depende de cámaras ni de modelos."],
    ["`motor_examen.py`", "Hilos del programa: lectura de video, rostros, objetos, segunda mirada, cámara de respaldo y evidencia."],
    ["`face.py`, `memoria.py`", "Detección y reconocimiento de rostros, galería de huellas, nitidez y mejores tomas."],
    ["`detector.py`, `capture.py`", "YOLO y seguimiento; lectura de video de archivo, cámara o celular con reconexión."],
    ["`ronda.py`, `vo.py`", "Ronda del vigilante, pasos y rumbo del celular, verificación dirigida y odometría visual."],
    ["`registro.py`, `panel.py`", "Inscripción por QR y panel de la pizarra."],
    ["`scripts/verificar.py`", "Revisión de punta a punta antes del examen."],
], [30, 70], "Módulos principales.", claro0=True))

html_cuerpo = "\n".join(cuerpo)

# ------------------------------------------------------------------ carátula, índice y página
toc_json = AQUI / "toc.json"
PAG = json.loads(toc_json.read_text(encoding="utf-8")) if toc_json.exists() else {}
def indice():
    f = ""
    for nivel, t in TOC:
        pg = PAG.get(t, "–")
        f += f'<div class="ti n{nivel}"><span>{md(t)}</span><span class="pg">{pg}</span></div>'
    return f

escudo = base64.b64encode((AQUI / "assets" / "escudo-unap.png").read_bytes()).decode()
def enlace(u): return f'<a href="{u}">{u}</a>' if u.startswith("http") else u
caratula = f'''
<section class="caratula">
  <div class="c u">UNIVERSIDAD NACIONAL DEL ALTIPLANO DE PUNO</div>
  <div class="c s">Facultad de Ingeniería Mecánica Eléctrica, Electrónica y Sistemas</div>
  <div class="c s b">Escuela Profesional de Ingeniería de Sistemas</div>
  <div class="c"><img src="data:image/png;base64,{escudo}" style="width:40mm;margin:7mm 0 6mm"></div>
  <div class="c g">CURSO: VISIÓN ARTIFICIAL · X CICLO · GRUPO B · 2026-II</div>
  <div class="c t1">PROYECTO DE LA SEGUNDA UNIDAD</div>
  <div class="c g2">TEMA</div>
  <div class="c t2">VEEDOR: CONTROL CONTINUO DE EXÁMENES PRESENCIALES CON VISIÓN ARTIFICIAL</div>
  <div class="c s sub">Detección de objetos, seguimiento, odometría visual y reconocimiento facial integrados</div>
  <div class="c g2" style="margin-top:7mm">DOCENTE</div>
  <div class="c n">Ing. Fernández Chambi, Mayenka</div>
  <div class="c g2" style="margin-top:5mm">PRESENTADO POR</div>
  <div class="c n">Arela Mamani, Franco Abondanshieri</div>
  <div class="c n">Apaza Mamani, Gian Marco</div>
  <div class="c n">Quispe Quispe, Shamely Angeles</div>
  <div class="c n">Layme Maquera, Jhon Clinton</div>
  <div class="c u2" style="margin-top:7mm">PUNO – PERÚ</div>
  <div class="c u2">2026</div>
  <table class="enl"><tr><td class="e1">Video comercial</td><td>{enlace(a.video) if a.video else '<span class="pend">Enlace por completar antes de entregar</span>'}</td></tr>
  <tr><td class="e1">Código fuente</td><td>{enlace(a.codigo)}</td></tr></table>
</section>
<section class="indice"><h1 class="sin">CONTENIDO</h1>{indice()}</section>
'''

css = """
@page{size:A4;margin:22mm 22mm 20mm;
  @top-left{content:"Proyecto de la segunda unidad · Veedor";font:8pt Cambria,serif;color:#667085;padding-bottom:3mm;border-bottom:.3mm solid #B8C2D6}
  @top-right{content:"Escuela Profesional de Ingeniería de Sistemas";white-space:nowrap;font:8pt Cambria,serif;color:#667085;padding-bottom:3mm;border-bottom:.3mm solid #B8C2D6}
  @bottom-left{content:"Universidad Nacional del Altiplano – Puno";white-space:nowrap;font:8pt Cambria,serif;color:#667085;padding-top:3mm;border-top:.3mm solid #B8C2D6}
  @bottom-right{content:"Página " counter(page);font:8pt Cambria,serif;color:#667085;padding-top:3mm;border-top:.3mm solid #B8C2D6}}
@page:first{margin:16mm 22mm 14mm;@top-left{content:none;border:0}@top-right{content:none;border:0}@bottom-left{content:none;border:0}@bottom-right{content:none;border:0}}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:11pt/1.5 Cambria,Georgia,serif;color:#222;text-align:justify;hyphens:auto}
h1,h2,.sans,th,td,figcaption,.cap,.ti,.caratula{font-family:"Segoe UI",Calibri,sans-serif}
h1{font-size:16pt;color:#1F3A6E;margin:7mm 0 3mm;break-after:avoid;text-align:left}
h1.sin{margin-top:0;font-size:17pt;margin-bottom:7mm}
h2{font-size:12pt;color:#2E5C9A;margin:5mm 0 2mm;break-after:avoid;text-align:left}
p{margin:0 0 2.6mm}
ul,ol{margin:0 0 3mm 7mm}li{margin-bottom:1.2mm}
p.clave{font-size:10pt;color:#344054}
code,p code{font:9.5pt Consolas,monospace;background:#EEF2F7;padding:0 1mm;border-radius:1mm}
figure{margin:3.5mm auto 4mm;break-inside:avoid;text-align:center}
figure svg{width:100%;height:auto;display:block}
figure img{display:block;margin:0 auto}
figcaption{font-size:8.8pt;color:#667085;margin-top:1.6mm;text-align:center}figcaption b{color:#1F3A6E}
.tabla{margin:3mm 0 4mm;break-inside:auto}.tabla.corta{break-inside:avoid}
.cap{font-size:8.8pt;color:#667085;margin-bottom:1.4mm;text-align:left;break-after:avoid}.cap b{color:#1F3A6E}
table{width:100%;border-collapse:collapse;font-size:8.8pt;text-align:left;hyphens:manual}
th{background:#1F3A6E;color:#fff;padding:1.6mm 2.2mm;font-weight:700;text-align:left}
td{padding:1.6mm 2.2mm;border:.3mm solid #D5DBE5;vertical-align:top}
td.k{background:#F6F8FB;font-weight:700}
tr{break-inside:avoid}
.caja{border-left:1.6mm solid #2E5C9A;background:#F6F8FB;padding:2.6mm 4mm;margin:3mm 0 4mm;font-size:10pt;break-inside:avoid;text-align:left}
.ref{font-size:9.5pt;margin:0 0 1.2mm;padding-left:7mm;text-indent:-7mm;line-height:1.35;text-align:left;hyphens:manual;word-break:break-word}
.pend{background:#FFF3E0;color:#B54708;padding:0 1.6mm;border-radius:1mm;font-weight:700}
a{color:#1F3A6E;word-break:break-all}
/* carátula */
.caratula{break-after:page;text-align:center;padding-top:2mm}
.caratula .c{margin:0}
.u{font-size:15pt;font-weight:700;color:#1F3A6E;margin-bottom:2mm!important}.s{font-size:10pt;color:#333}.b{font-weight:700;margin-bottom:0}
.g{font-size:9pt;color:#667085;margin-bottom:5mm!important}.t1{font-size:20pt;font-weight:700;color:#1F3A6E;margin-bottom:1mm!important}
.g2{font-size:8pt;color:#667085;margin-bottom:1mm!important}.t2{font-size:14pt;font-weight:700;color:#1F3A6E;margin:0 8mm 2mm!important;line-height:1.25}
.sub{font-size:10pt;margin-bottom:1mm!important}.n{font-size:10.5pt;color:#333;margin-bottom:.6mm!important}.u2{font-size:11pt;font-weight:700;color:#1F3A6E}
table.enl{margin:7mm auto 0;width:92%;border-collapse:collapse;font-size:8.8pt;text-align:left}
table.enl td{border:.3mm solid #D5DBE5;padding:1.6mm 2.4mm}td.e1{background:#F6F8FB;font-weight:700;width:30%;color:#475467}
/* índice */
.indice{break-after:page}
.ti{display:flex;justify-content:space-between;border-bottom:.2mm dotted #B8C2D6;padding:1.1mm 0;font-size:10pt;text-align:left}
.ti.n1{font-weight:700;color:#1F3A6E;margin-top:1.6mm}.ti.n2{padding-left:7mm;color:#333}.ti .pg{color:#1F3A6E;font-weight:700}
"""
html = f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Veedor · Informe del proyecto de la segunda unidad</title><style>{css}</style></head><body>{caratula}{html_cuerpo}</body></html>'
(AQUI / "Informe_Veedor.html").write_text(html, encoding="utf-8")
json.dump([t for _, t in TOC], open(AQUI / "toc-titulos.json", "w", encoding="utf-8"), ensure_ascii=False)

# ------------------------------------------------------------------ imprimir y calcular páginas del índice
def imprimir():
    pdf = AQUI / "Informe_Veedor.pdf"; pdf.unlink(missing_ok=True)
    perfil = Path(tempfile.gettempdir()) / "perfil_pdf_informe"
    subprocess.run([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={perfil}", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", "--virtual-time-budget=8000", f"--print-to-pdf={pdf}", (AQUI / "Informe_Veedor.html").as_uri()], check=True)
    for _ in range(40):
        if pdf.exists() and pdf.stat().st_size > 1000: break
        time.sleep(0.5)
    return pdf

import fitz  # noqa: E402
def paginas(pdf):
    doc = fitz.open(pdf); res = {}
    for _, t in TOC:
        plano = " ".join(re.sub(r"[*`]", "", t).split())
        for i in range(2, len(doc)):
            bloques = [" ".join(b[4].split()) for b in doc[i].get_text("blocks")]
            if any(b == plano or b.startswith(plano) for b in bloques):
                res[t] = i + 1; break
    return res, len(doc)

pdf = imprimir()
pag, n = paginas(pdf)
if pag != PAG:
    toc_json.write_text(json.dumps(pag, ensure_ascii=False, indent=1), encoding="utf-8")
    PAG = pag
    html = html.replace(re.search(r'<section class="indice">.*?</section>', html, re.S).group(0), f'<section class="indice"><h1 class="sin">CONTENIDO</h1>{indice()}</section>')
    (AQUI / "Informe_Veedor.html").write_text(html, encoding="utf-8")
    pdf = imprimir(); pag2, n = paginas(pdf)
    if pag2 != pag:  # el índice no cambia de longitud, pero se confirma
        toc_json.write_text(json.dumps(pag2, ensure_ascii=False, indent=1), encoding="utf-8")
sin = [t for _, t in TOC if t not in PAG]
print(f"páginas: {n} | títulos sin página: {sin}")

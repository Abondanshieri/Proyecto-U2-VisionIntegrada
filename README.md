# Veedor: control continuo de exámenes presenciales mediante visión artificial

Proyecto de la segunda unidad del curso de Visión Artificial.
Universidad Nacional del Altiplano de Puno, Escuela Profesional de Ingeniería de Sistemas, X ciclo, grupo B.

**Integrantes**

- Franco Abondanshieri Arela Mamani
- Gian Marco Apaza Mamani
- Shamely Angeles Quispe Quispe
- Jhon Clinton Layme Maquera

**Entregables**

- [Informe del proyecto (PDF)](docs/informe/Informe_Veedor.pdf)
- [Video comercial](https://drive.google.com/file/d/1SMPEwYSNncpXJg38_p524IkGkcp89L1S/view?usp=sharing)

## Qué hace

Veedor observa un examen con una cámara fija y avisa al docente de lo que conviene revisar. Integra cuatro técnicas:

| Técnica | Uso en el programa | Herramienta |
|---|---|---|
| Detección de objetos | Personas, celulares, laptops y audífonos | YOLO11n y YOLOv8n (Open Images) |
| Seguimiento | Mantiene la identidad de cada persona entre cuadros | ByteTrack |
| Reconocimiento facial | Verifica que cada asiento lo ocupe su titular | YuNet y SFace |
| Odometría visual | Recorrido de la cámara del vigilante durante la ronda | Implementación propia y sensores del celular |

El programa apoya al vigilante; no sanciona a nadie. Cada alerta queda pendiente hasta que una persona la revisa.

## Instalación

Requiere Python 3.12 (mínimo 3.10). Funciona sin tarjeta de video.

```
python -m pip install -r requirements.txt
python scripts/download_models.py
```

## Uso

```
python scripts/examen.py                  # panel del examen en http://127.0.0.1:8100
python scripts/examen.py --sin-ngrok      # sin túnel público (solo pruebas locales)
python scripts/run.py --source 0          # demostración del procesamiento con la webcam
python scripts/run.py --source video.mp4  # la misma demostración sobre un video
```

El registro de rostros y la ronda desde el celular necesitan [ngrok](https://ngrok.com/) instalado, porque el celular exige una conexión segura.

La detección de audífonos usa un modelo adicional (`models/yolov8n-oiv7.onnx`, exportado desde los pesos publicados por Ultralytics). Si no está, el resto del programa funciona igual.

## Pruebas

```
python -m pytest
```

## Organización

| Carpeta | Contenido |
|---|---|
| `src/visionint/` | Programa: detección, rostros, odometría, reglas del examen, panel y ronda |
| `scripts/` | Arranque, registro, calibración y mediciones |
| `tests/` | Pruebas automáticas |
| `docs/` | Informe y guía para el día de la demostración |
| `video/` | Fuentes del video comercial |

## Privacidad

Los rostros son datos sensibles (Ley 29733 y DS 016-2024-JUS). El programa guarda solo vectores numéricos, nunca fotografías del registro, en una carpeta que no se sube al repositorio. El registro pide consentimiento y la galería se borra con `python scripts/registro.py --borrar`.

## Licencias de terceros

Ultralytics YOLO se distribuye bajo AGPL-3.0; un uso comercial requiere su licencia empresarial. El análisis está en el informe.

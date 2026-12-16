# Día de la exposición: lista corta

Antes de entrar al salón
1. Laptop **enchufada** (el verificador avisa si va con batería). iPhone enchufado también si se usa como cámara.
2. Hotspot: si el iPhone es la cámara, que la laptop esté **en el hotspot del propio iPhone** (así la imagen llega a 10-30 cuadros/s; a través de otro celular baja a 2).
   Las redes de la UNAP aíslan a los equipos entre sí: no sirven para la cámara.

Arranque (en este orden)
1. iPhone: abrir **IP Camera Lite**, lente **Back Camera** (el normal), la mayor resolución, iniciar el servidor, pantalla encendida y sin bloqueo.
2. Laptop: `iniciar_iphone.bat "<enlace ipcamera://... que muestra la app>"`  (o `iniciar.bat` para usar solo la webcam).
3. HDMI al ViewBoard, Win+P -> Extender. Abrir el panel: http://127.0.0.1:8100 en esa pantalla (pantalla completa, F11).
4. `python scripts/verificar.py` -> todo OK. AVISO de «Cámara de respaldo» = el iPhone no responde y se está usando la webcam.

Durante
- Iniciar examen con el mouse. Alertas en la pestaña Alertas; la foto de evidencia es la más nítida del primer segundo.
- Ronda: botón «Conectar celulares» -> QR «Vigilante». Acércate a **un metro o menos** de cada persona. Cuadro verde con el código = inscrito; ámbar «Sin registrar» (con el examen iniciado queda como alerta); gris «Acércate».

Si algo falla
- Imagen congelada: el panel dice «La cámara dejó de enviar imagen hace N s». Si es el iPhone, el programa pasa solo a la webcam y vuelve cuando él responde.
- **Nunca** cerrar el programa de golpe ni probar el puerto 8081 con sockets: la app del iPhone atiende a un solo cliente y se cuelga. Cerrar con `POST http://127.0.0.1:8100/api/salir` (o volver a correr `iniciar_iphone.bat`, que lo hace).
- Al terminar: `python scripts/registro.py --borrar` (borra los rostros inscritos) y restaurar la suspensión de la laptop.

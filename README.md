# Visor diario de Camposoto

Página móvil instalable con seis recortes PNG: tabla de viento Windguru, presión, estado actual de marea, coeficientes de mañana y tarde, curva y actividad solunar. También muestra una lista textual de los próximos siete días con su actividad de pesca estimada. En móvil, la tabla de viento se desplaza horizontalmente; los otros cinco bloques se ajustan al ancho de la tarjeta. Toca cualquier imagen para abrirla a tamaño completo. El botón de compartir envía el enlace del visor. El script captura solo esos bloques de las páginas de San Fernando y extrae las fechas y niveles de actividad de pesca; en la preparación inicial selecciona las opciones explícitas de rechazo de cookies opcionales. No intenta eludir controles anti-bot. Un error conserva las capturas y previsión anteriores, queda escrito en `captures/status.json` y devuelve código de salida distinto de cero.

## Preparación

Requiere Python 3.9 o posterior. En Windows, desde esta carpeta:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
```

Las URLs y los selectores de `config.json` apuntan a los bloques de San Fernando inspeccionados. La ficha de Windguru resuelta es la estación AEMET de San Fernando; si necesitas otro spot (por ejemplo, UCA-INMAR), cambia `sources[0].url` por su URL directa.

La primera vez, ejecuta `.\.venv\Scripts\python capture.py --setup-consent`. El script pulsa **Rechazar todo** en Windguru y **BLOQUEAR TODO** en Tabla de mareas, verifica que se cierre cada aviso y guarda la sesión localmente en `.capture-state/` (excluida de Git). No acepta cookies opcionales. Luego ejecuta `capture.py` normalmente. Si cambian los controles, la preparación falla explícitamente y no guarda una preferencia dudosa.

Ante cambios de diseño, puedes sustituir un selector por `clip` con `x`, `y`, `width`, `height` y, si hace falta, `scroll_y`; las coordenadas usan píxeles CSS del viewport de cada fuente.

```powershell
.\.venv\Scripts\python capture.py
```

Si el proveedor bloquea la automatización, utiliza los enlaces directos de la página en vez de intentar saltarse el bloqueo.

## Página / PWA

Publica `index.html`, `styles.css`, `app.js`, `sw.js`, `manifest.webmanifest`, `icon.svg` y `captures/` en el mismo directorio. Para una prueba local:

```powershell
py -m http.server 8000
```

Abre `http://localhost:8000`. El dashboard vuelve a consultar el estado al abrirse, al volver a primer plano y cada 15 minutos. En el iPhone, sirve la página desde HTTPS (por ejemplo, GitHub Pages) y usa **Compartir → Añadir a pantalla de inicio**. Safari requiere HTTPS para el service worker; la instalación PWA no funciona desde una dirección LAN HTTP normal.

## Actualización diaria

En este equipo ya está creada la tarea `CamposotoDailyCapture`, diaria a las 06:00. Ejecuta `powershell.exe -NoProfile -ExecutionPolicy Bypass -File publish_daily.ps1` desde la carpeta del proyecto. El script captura los bloques, publica solo `captures/` y no sube `.capture-state/` (cookies/sesión). El usuario debe tener sesión iniciada y el PC estar encendido y conectado a Internet. Si el equipo estaba apagado, intenta ejecutarla al volver a estar disponible.

El workflow `.github/workflows/deploy.yml` publica el dashboard en GitHub Pages cuando hay cambios en `main`. Pages debe estar habilitado en **Settings → Pages → Build and deployment → Source: GitHub Actions**. GitHub Pages solo sirve la página; la captura diaria se ejecuta en este PC para no compartir la sesión de cookies con terceros.

En Linux/macOS, con el entorno ya instalado, una entrada de cron equivalente es:

```cron
0 6 * * * cd /ruta/al/proyecto && .venv/bin/python capture.py >> capture.log 2>&1
```

Tras cada cambio de diseño, vuelve a inspeccionar los selectores y valida las imágenes. Revisa `captures/status.json` y el código de salida del proceso para detectar bloqueos o selectores obsoletos. En GitHub Pages publica también los PNG generados; Pages por sí solo no ejecuta el navegador ni el script de captura.

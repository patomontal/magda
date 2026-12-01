# Caminantes San Rafael 2027

Sitio del campamento de la Comunidad Caminante Inti Huasi (Grupo Scout 037 Santa María Magdalena).

- **Cronograma y actividades:** salen en vivo de la planilla [Caminantes San Rafael 2027 – Actividades](https://docs.google.com/spreadsheets/d/1naWns07iB4nrAgr9DMt_LixHIq8APd_iaWK01E1WI78/edit). Lo que cambies ahí se ve al abrir el sitio.
- **Fichas REME:** cada documento (Word o Google Docs) que se suba a la carpeta **ACTIVIDADES** de Drive aparece solo en el sitio, en la sección «Fichas REME». Una GitHub Action revisa la carpeta cada 30 minutos. Si el nombre de la ficha coincide con una actividad de la planilla, la tarjeta de esa actividad muestra el enlace «Ver ficha REME completa».

Los documentos con «planificación» o «cronograma» en el nombre no se publican como fichas.

## Puesta en marcha (una sola vez)

1. **Activar GitHub Pages.** En este repo: *Settings → Pages → Build and deployment → Source:* **GitHub Actions**.
2. **Crear una cuenta de servicio de Google** (es un «usuario robot» que solo puede leer lo que le compartas):
   1. Entrá a <https://console.cloud.google.com/>, creá un proyecto (por ejemplo «inti-huasi-sitio»).
   2. En *APIs y servicios → Biblioteca*, buscá **Google Drive API** y tocá **Habilitar**.
   3. En *IAM y administración → Cuentas de servicio*, tocá **Crear cuenta de servicio**, ponele un nombre y terminá (no hace falta darle roles).
   4. Entrá a la cuenta creada → pestaña *Claves* → *Agregar clave → Crear clave nueva → JSON*. Se descarga un archivo `.json`. Guardalo bien: es una contraseña.
3. **Compartir la carpeta ACTIVIDADES** con el mail de la cuenta de servicio (termina en `@….iam.gserviceaccount.com`) como **Lector**.
4. **Guardar la clave en GitHub.** En este repo: *Settings → Secrets and variables → Actions → New repository secret*. Nombre: `GOOGLE_SERVICE_ACCOUNT_JSON`. Valor: pegá todo el contenido del archivo `.json`.
5. **Primera corrida.** En la pestaña *Actions → Actualizar sitio → Run workflow*. Cuando termina, el sitio queda en `https://patomontal.github.io/magda/`.

## Cómo funciona

- `index.html`: el sitio. Lee la planilla (compartida como «cualquiera con el enlace») y `fichas/fichas.json`.
- `scripts/sync_fichas.py`: baja de Drive solo las fichas nuevas o modificadas, las convierte a HTML con pandoc y genera `fichas/`. Si una ficha se borra de Drive, se borra del sitio.
- `.github/workflows/sitio.yml`: corre el script cada 30 minutos (y a mano desde *Actions*), guarda los cambios en el repo y publica en GitHub Pages.

Para probar con archivos `.docx` locales: `python scripts/sync_fichas.py --local carpeta/con/fichas`.

> GitHub pausa las tareas programadas si el repo pasa 60 días sin cambios. Si eso pasa, se reactiva desde la pestaña *Actions*.

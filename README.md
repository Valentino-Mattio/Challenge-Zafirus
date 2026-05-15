# Repo Smart Finder

Un MVP simple y defendible para encontrar los mejores repositorios en GitHub a partir de una consulta técnica en lenguaje natural.

## ¿Qué hace el proyecto?

Repo Smart Finder recibe una consulta humana (ej: "autenticación con JWT") y un lenguaje de programación, y busca en GitHub los mejores repositorios. A diferencia de una búsqueda tradicional que se basa casi exclusivamente en cantidad de estrellas, esta herramienta descarga, evalúa y califica resultados usando múltiples métricas de "salud" del código.

## ¿Por qué es mejor que GitHub Search normal?

- **Expande la intención:** Entiende términos coloquiales y los mapea a los keywords reales de la industria (ej: *autenticación* -> *auth, jwt, token, security*).
- **Filtra "basura":** Ignora repositorios abandonados, cursos, demos, prácticas y tutoriales, entregando solo repositorios utilizables en producción.
- **Evalúa la salud:** Penaliza repositorios que no han sido actualizados en años o que tienen una alta proporción de *issues* abiertos.
- **Multidimensional:** No te muestra el repositorio más popular si está obsoleto; pondera actividad reciente, relevancia estricta de las palabras y salud de la comunidad de forma balanceada.

## Instalación

1. Clona el repositorio (o extrae el zip):
   ```bash
   git clone <url-del-repo>
   cd repo-smart-finder
   ```

2. Crea y activa un entorno virtual (opcional pero recomendado):
   ```bash
   python -m venv venv
   source venv/bin/activate  # En Linux/Mac
   venv\Scripts\activate     # En Windows
   ```

3. Instala las dependencias:
   ```bash
   python -m pip install -r requirements.txt
   ```

> Nota: estas versiones ya son compatibles con Python 3.14, que era el entorno del proyecto al momento de la corrección.

## Cómo configurar GITHUB_TOKEN

El uso de un token es opcional, pero **altamente recomendado** para evitar los estrictos límites de llamadas (*rate limits*) de la API pública de GitHub.

1. Copia el archivo de ejemplo:
   ```bash
   cp .env.example .env
   ```
2. Ve a [GitHub Tokens](https://github.com/settings/tokens) y genera un "Personal Access Token (classic)" sin ningún permiso especial (solo necesitas leer repositorios públicos).
3. Pega tu token en el archivo `.env`:
   ```env
   GITHUB_TOKEN=tu_token_aqui
   ```

## Cómo correr la CLI

Para usar la herramienta desde la terminal con una interfaz interactiva amigable basada en `rich`:

```bash
./run.sh
```

En Windows:

```bat
run.bat
```

El programa te pedirá:
- **Technical query:** (ej: "procesar PDFs")
- **Programming language:** (ej: "Python")

Para correr los 3 ejemplos del README con tablas y minicomparación:

```bash
./run.sh examples
```

En Windows:

```bat
run.bat examples
```

## Cómo correr FastAPI

Si prefieres usar la API REST:

```bash
uvicorn main:app --reload
```

### Endpoint `/search`

- **Método:** `POST`
- **URL:** `http://127.0.0.1:8000/search`
- **Body (JSON):**
  ```json
  {
    "query": "autenticación con JWT",
    "language": "Python"
  }
  ```

El endpoint devolverá un JSON estructurado con la query procesada, los resultados individuales con su *score* y *razón*, y una minicomparación final.

## Fórmula de Scoring

El puntaje base es de 100 puntos y se divide de la siguiente manera:

1. **Recency (30%):** Puntaje decreciente según la fecha del último commit (30 días = 1.0, 90 días = 0.8, etc.).
2. **Relevance (25%):** Porcentaje de acierto de los términos expandidos en el nombre, descripción y *topics* del repositorio.
3. **Stars (15%):** Escala logarítmica para evitar que un proyecto con 100k estrellas opaque injustamente a uno excelente con 1k.
4. **Health (8%):** Relación de *issues* abiertos contra cantidad de estrellas.
5. **Forks (8%):** Escala logarítmica de la cantidad de *forks*.
6. **Docs/description (5%):** Si el repositorio tiene una descripción sustancial (>20 caracteres).
7. **License (5%):** Si el proyecto cuenta con una licencia formal especificada.
8. **Topics (4%):** Si el creador se tomó el tiempo de etiquetarlo (topics > 0).

**Penalizaciones defensivas:** 
Si a pesar de los filtros iniciales, se detecta un repositorio archivado (-40 pts), que es un fork (-25 pts) o tiene palabras clave de "tutorial/demo" (-15 pts), su puntaje disminuye drásticamente.

## Cómo se construye el query

1. **Normalización:** Se limpia la entrada del usuario eliminando *stopwords* comunes en español e inglés (ej: "de", "con", "en").
2. **Expansión (Intent Mapping):** Se busca cada palabra limpia en un diccionario. Si encuentra coincidencias (ej: "excel"), inyecta keywords potentes ("excel", "csv", "pandas", "openpyxl", "spreadsheet").
3. **Compilación:** Las palabras resultantes se envuelven en comillas (si contienen espacios) y se combinan con `OR`, usando hasta 6 términos para respetar el límite de GitHub Search. Finalmente, se agregan sufijos fijos obligatorios de GitHub Search API: `language:Python archived:false fork:false`.

## Cómo se maneja Rate Limit

La API de GitHub tiene límites de 60 solicitudes por hora sin autenticación y alrededor de 5.000 solicitudes por hora con un token personal. Para minimizar la cantidad de llamadas:

1. **Recurrimos primero a `pushed_at`:** Usamos la fecha `pushed_at` que viene en la respuesta de búsqueda como indicio de actividad reciente. De esta manera, no hacemos decenas de solicitudes adicionales por repositorio sólo para saber cuándo fue el último commit.
2. **Pedimos el commit exacto sólo para el top 5:** Una vez ordenados los candidatos por puntuación, consultamos el endpoint de commits (`per_page=1`) *solo para los 5 mejores*, de forma que el usuario vea la fecha real del último commit sin saturar la API.
3. **Manejo de errores explícito:** Si GitHub devuelve un código diferente de 200 (por ejemplo, por haber alcanzado el rate limit), el programa imprime el código y parte del mensaje para que sepas qué hacer (como configurar el `GITHUB_TOKEN`).

Con un token en el `.env` amplías los límites de 60 peticiones/hora a unos ~5.000 peticiones/hora. Además, la lógica de pedir únicamente 5 commits en lugar de hasta 40 reduce la latencia y las posibilidades de ser bloqueado.

## Qué cambiaría para 100+ devs (Escalabilidad)

Si la herramienta fuera usada por un equipo de más de 100 desarrolladores diariamente:
1. **Cache de Redis compartida:** Guardaría las respuestas de repos y los últimos commits durante 12 o 24 horas usando Redis. Gran parte de las búsquedas tienden a repetirse y no es necesario consultar a GitHub en cada ocasión.
2. **GitHub App en vez de PAT:** Crearía una GitHub App para autenticación corporativa y *rate limits* mucho mayores a nivel organización, evitando atar el sistema al *Personal Access Token* de un solo usuario.
3. **Worker asíncrono:** Usaría `asyncio` (`aiohttp`/`httpx`) para hacer el *fetch* de los últimos commits de todos los repositorios devueltos de forma paralela en lugar de secuencial.

---

## 3 Ejemplos de Output Esperado

*(Nota: los resultados y puntajes específicos pueden variar con el tiempo).*

### 1. "autenticación con JWT" / Python
- **GitHub Query:** `jwt OR authentication OR auth OR token OR security language:Python archived:false fork:false`
- **Resultados Típicos:** `PyJWT`, `FastAPI-Users` o `django-rest-framework-simplejwt`.
- **Reason:** "Good balance between relevance, freshness and documentation." o "High relevance to the query, very recent activity, strong community adoption."

### 2. "procesar PDFs" / Python
- **GitHub Query:** `pdf OR pypdf OR pdfplumber OR "pdf processing" OR "pdf manipulation" language:Python archived:false fork:false`
- **Resultados Típicos:** `pypdf`, `pdfplumber`, `PyMuPDF`.
- **Reason:** "High relevance to the query, active maintenance."

### 3. "boilerplate FastAPI" / Python
- **GitHub Query:** `boilerplate OR template OR starter OR cookiecutter OR fastapi OR api language:Python archived:false fork:false`
- **Resultados Típicos:** `full-stack-fastapi-postgresql`, `fastapi-template`.
- **Reason:** Repositorios estructurados de *starter kits* ordenados por actividad reciente y calidad de documentación.

---

## Cómo explicarlo en el video

Para el video de 5-10 minutos, sigue este esquema argumental:

1. **El Problema:** GitHub Search trae demasiados candidatos; la mayoría son demos universitarias, repos abandonados o proyectos sin documentación.
2. **Mi Solución (La herramienta):** Este programa *filtra basura* y califica proyectos para la vida real.
3. **Expansión de Intención:** Explicar cómo el usuario dice "pdf" pero el programa busca "pdfplumber", "pdf processing".
4. **Scoring:** Mostrar el código y explicar brevemente la fórmula: las estrellas ayudan, pero *no deciden solas*; se prioriza la **actividad reciente**, las **issues resueltas**, y la **relevancia estricta**.
5. **Penalizaciones:** Mencionar por qué se penalizan archivados, forks, demos y tutoriales.
6. **Autenticación (Rate limits):** Mostrar el `.env` y explicar que con el Token de GitHub se mejora el límite de peticiones.
7. **El Futuro (Escalabilidad):** Mencionar la sección final: "Para 100+ devs usaría Redis, una GitHub App y consultas asíncronas para el caché y velocidad."

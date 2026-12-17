# RAG Clínico Sintético — API de Consulta y Recuperación Vectorial

Sistema **RAG (Retrieval-Augmented Generation)** sobre documentación clínica sintética (resultados de laboratorio, evoluciones médicas, recetas y epicrisis), diseñado para demostrar trazabilidad con citas (`[Folio | Fecha]`), manejo de casos borde clínicos (homónimos y cambios de medicación) y despliegue en contenedor con FastAPI, Supabase (`pgvector`) y OpenRouter.

> **Aviso:** Todos los pacientes, folios y documentos clínicos de este proyecto son **100 % sintéticos** y fueron creados con fines técnicos y de portafolio. No representan información ni indicación médica real.

---

## Arquitectura y Stack Tecnológico

* **API / Backend:** FastAPI + Uvicorn + Pydantic
* **Base de datos vectorial:** Supabase PostgreSQL con extensión `pgvector` (`public.chunks_clinicos`)
* **Embeddings locales:** `sentence-transformers` (`paraphrase-multilingual-MiniLM-L12-v2`, 384 dimensiones)
* **Generación (LLM):** OpenRouter API (con soporte configurable por entorno) y *fallback* automático a modo `mock_sin_llm`
* **Datos sintéticos:** Python + Pydantic + ReportLab (PDFs)
* **Contenerización:** Docker & Docker Compose

### Flujo General

1. **Generación e Ingesta (`data/`, `app/ingestion/`):** Creación de documentos clínicos sintéticos en PDF con metadatos (`paciente_id`, `folio`, `fecha`, `tipo_doc`), extracción, *chunking* y generación de embeddings locales.
2. **Persistencia Vectorial (`app/db.py`):** Almacenamiento y búsqueda por similitud en `public.chunks_clinicos` (`pgvector`).
3. **Consulta y Redacción (`POST /query`, `app/rag/generator.py`):** Recuperación de fragmentos relevantes (con filtros opcionales) y generación de respuesta guiada por `SYSTEM_PROMPT_CLINICO`, citando `[Folio: <folio> | Fecha: <fecha>]` y cayendo a `mock_sin_llm` si no hay clave o falla la API externa.

---

## Demo

Todos los GIFs de demostración se encuentran en `docs/`:

### 1. Ingreso de consulta con `top_k` y `paciente_id` en FastAPI
Se escribe la consulta en la interfaz interactiva de FastAPI especificando `top_k` y el identificador del paciente antes de ejecutar `POST /query`.

![Ingreso de consulta con top_k y paciente_id en FastAPI](docs/gifs/video%201.gif)

### 2. Resultado de la consulta con respuesta y fuentes
Se observa la respuesta generada con su cita de folio y fecha, el modo utilizado y el detalle de los fragmentos recuperados (`fuentes`) con sus respectivos *scores*.

![Resultado de la consulta en FastAPI](docs/gifs/video%202.gif)

### 3. Corroboración en los documentos PDF sintéticos
Se abren y muestran los documentos PDF *mock* referenciados por la respuesta para comprobar que los datos, dosis o fechas coinciden con la fuente original.

![Documentos PDF sintéticos que corroboran la respuesta](docs/gifs/video%203.gif)

### 4. Consulta sin `paciente_id`
Se ejecuta una pregunta sin filtrar por `paciente_id` para revisar cómo responde el sistema cuando no se acota el identificador del paciente.

![Consulta sin paciente_id](docs/gifs/video%204.gif)

### 5. Consulta fuera de dominio (*off-topic*) con `paciente_id`
Se realiza una pregunta ajena al contexto clínico incluyendo un `paciente_id`, mostrando cómo se comporta el sistema ante consultas sin evidencia clínica relevante.

![Consulta off-topic con paciente_id](docs/gifs/video%205.gif)

---

## Endpoints Disponibles

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/health` | Comprueba el estado del servicio e inicializa el modelo de embeddings. |
| `POST` | `/ingest` | Ejecuta el flujo de carga, *chunking* e indexación de documentos. |
| `POST` | `/query` | Busca fragmentos en `pgvector` y genera la respuesta con trazabilidad de fuentes. |

Ejemplo de petición a `POST /query`:

```json
{
  "pregunta": "¿Cuál es el ajuste o dosis de Atorvastatina y en qué fecha ocurrió?",
  "top_k": 3,
  "paciente_id": "P-002",
  "tipo_doc": "evolucion"
}
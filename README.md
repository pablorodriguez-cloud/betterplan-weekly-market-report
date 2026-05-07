# Informe Semanal Betterplan — Pipeline

Generador automatizado del Resumen Semanal de Mercados.

## Estado

**v0.1** — Capa de datos + generación del PDF. Sin dashboard todavía (próxima iteración).

## Setup

1. **Python 3.11+** (probado en 3.12).
2. Crear virtualenv e instalar dependencias:
   ```bash
   python -m venv .venv
   source .venv/bin/activate           # o `.venv\Scripts\activate` en Windows
   pip install -r requirements.txt
   ```
3. **Dependencia del sistema:** WeasyPrint requiere libcairo + pango. En macOS:
   ```bash
   brew install cairo pango gdk-pixbuf libffi
   ```
4. Copiar `.env.example` a `.env` y rellenar con las credenciales del Banco Central de Chile:
   ```bash
   cp .env.example .env
   # editar .env con tu editor favorito
   ```

## Uso

### Validar el pipeline contra el informe del 24-04-2026

```bash
python -m tests.test_validacion
```

Este test descarga datos en vivo (yfinance + BCCh) hasta el 24/04/2026, calcula los
retornos y los compara contra los publicados en el informe original. Tolerancia: ±0.05%.

### Generar un informe para una fecha de cierre

```bash
python -m src.pipeline --fecha 2026-04-24
```

Genera `outputs/Informe_Semanal_AAAAMMDD.pdf` y `outputs/Informe_Semanal_AAAAMMDD.html`.

## Estructura

```
src/
  config.py            # carga .env, define instrumentos, fechas
  data/
    yahoo.py           # cliente yfinance (índices, commodities, FX)
    bcch.py            # cliente BCCh (UF, BCU10, dep 90d)
    excel_legacy.py    # lee el Excel actual (fallback / Singular)
    cache.py           # SQLite local
  compute/
    returns.py         # cálculo de retornos 1S / 1M / YTD / 1Y
  render/
    charts.py          # genera SVGs editoriales
    template.py        # inyecta datos en HTML (Jinja2)
    pdf.py             # HTML → PDF (WeasyPrint)
  pipeline.py          # orquestador end-to-end

templates/
  informe.html         # plantilla parametrizada

tests/
  test_validacion.py   # test contra informe del 24-04-2026

cache/
  market_data.db       # SQLite con histórico (no se versiona)
```

## Notas

- El módulo `excel_legacy.py` lee `Informe_Semanal_Mercados___Datos.xlsx` y existe por
  dos razones: (1) es la fuente del dato Bonos Corp UF mientras Singular esté en stand-by,
  y (2) sirve como fuente de fallback de cualquier otro indicador si una API falla.
- El test de validación es la prueba de aceptación del pipeline. Si pasa, los números
  generados son confiables.

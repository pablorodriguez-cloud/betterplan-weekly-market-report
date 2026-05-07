"""
Configuración central del pipeline.

Define el catálogo de instrumentos con su fuente de datos, ticker/serie,
formato y propiedades de display. Este es el ÚNICO lugar donde se modifica
el universo de instrumentos del informe.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

# Cargar variables de entorno del .env si existe
load_dotenv()

# ---------- Rutas del proyecto ----------
ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
OUTPUTS_DIR = ROOT / "outputs"
TEMPLATES_DIR = ROOT / "templates"

CACHE_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR.mkdir(exist_ok=True)

# ---------- Credenciales ----------
BCCH_USER = os.getenv("BCCH_USER", "")
BCCH_PASS = os.getenv("BCCH_PASS", "")

EXCEL_LEGACY_PATH = Path(
    os.getenv("EXCEL_LEGACY_PATH") or (ROOT / "Informe_Semanal_Mercados___Datos.xlsx")
)


# ---------- Catálogo de instrumentos ----------
@dataclass(frozen=True)
class Instrument:
    """Definición canónica de un instrumento del informe."""
    key: str            # identificador interno único, ej: "sp500"
    display: str        # nombre para mostrar, ej: "S&P 500"
    source: str         # 'yahoo' | 'bcch' | 'excel_legacy'
    code: str           # ticker yfinance, código BCCh, o nombre de hoja Excel
    currency: str       # USD, EUR, CLP, etc.
    category: str       # 'index' | 'rate' | 'commodity' | 'fx'
    decimals: int = 2   # decimales para display de precio
    is_rate: bool = False  # True si es una tasa (no se calculan retornos pct)


INSTRUMENTS: list[Instrument] = [
    # --- Índices accionarios ---
    Instrument("sp500",      "S&P 500",       "yahoo", "^GSPC",      "USD", "index", 2),
    Instrument("nasdaq",     "Nasdaq 100",    "yahoo", "^NDX",       "USD", "index", 2),
    Instrument("eurostoxx",  "Euro Stoxx 50", "yahoo", "^STOXX50E",  "EUR", "index", 2),
    Instrument("dow",        "Dow Jones",     "yahoo", "^DJI",       "USD", "index", 2),
    Instrument("ipsa",       "IPSA",          "excel_legacy", "IPSA", "CLP", "index", 2),

    # --- Renta fija internacional (tasas) ---
    Instrument("ust2y",  "US Treasury 2-yr",  "yahoo", "^IRX",  "USD", "rate", 2, is_rate=True),
    Instrument("ust10y", "US Treasury 10-yr", "yahoo", "^TNX",  "USD", "rate", 2, is_rate=True),

    # --- Renta fija nacional (BCCh) ---
    # Códigos validados directo contra la API del BCCh el 30-04-2026.
    # dep90 = "Tasa de depósito bolsa, pesos a 90 días" (mercado secundario)
    # bcu10 = "Bonos en UF a 10 años, mercado secundario"
    Instrument("dep90",   "Depósitos CLP 90d",   "bcch", "F022.TDB.TIS.D090.NO.Z.D", "CLP", "rate", 2, is_rate=True),
    Instrument("bcu10",   "BCU 10y",             "bcch", "F022.BUF.TIS.AN10.UF.Z.D", "CLP", "rate", 2, is_rate=True),
    # Bonos Corp UF 2y: Singular, en stand-by; mientras tanto se lee del Excel.
    Instrument("bcorpuf", "Bonos Corp UF 2y",    "excel_legacy", "Datos!K", "CLP", "rate", 2, is_rate=True),

    # --- Materias primas ---
    Instrument("cobre", "Cobre",       "yahoo", "HG=F", "USD", "commodity", 2),
    Instrument("oro",   "Oro",         "yahoo", "GC=F", "USD", "commodity", 2),
    Instrument("wti",   "Petróleo WTI","yahoo", "CL=F", "USD", "commodity", 2),

    # --- Monedas ---
    Instrument("usdclp", "USD/CLP", "yahoo", "USDCLP=X", "CLP", "fx", 2),
    Instrument("eurclp", "EUR/CLP", "yahoo", "EURUSD=X", "CLP", "fx", 2),   # se multiplica × USD/CLP en pipeline
    Instrument("gbpclp", "GBP/CLP", "yahoo", "GBPUSD=X", "CLP", "fx", 2),  # se multiplica × USD/CLP en pipeline
    Instrument("usdbrl", "USD/BRL", "yahoo", "USDBRL=X", "USD", "fx", 2),
    Instrument("usdmxn", "USD/MXN", "yahoo", "USDMXN=X", "USD", "fx", 2),
    Instrument("usdcnh", "USD/CNH", "yahoo", "USDCNY=X", "USD", "fx", 2),
]

# Lookup helpers
INSTRUMENTS_BY_KEY = {i.key: i for i in INSTRUMENTS}


def get(key: str) -> Instrument:
    if key not in INSTRUMENTS_BY_KEY:
        raise KeyError(f"Instrumento '{key}' no encontrado en el catálogo.")
    return INSTRUMENTS_BY_KEY[key]


def by_source(source: str) -> list[Instrument]:
    return [i for i in INSTRUMENTS if i.source == source]


def by_category(category: str) -> list[Instrument]:
    return [i for i in INSTRUMENTS if i.category == category]

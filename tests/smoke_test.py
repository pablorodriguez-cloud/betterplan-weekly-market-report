"""
Smoke test offline: valida la LÓGICA de cálculo de retornos usando solo el
Excel legacy. No requiere yfinance ni BCCh.

Lee las hojas históricas del Excel ('UF', 'IPSA', 'SYP500') y calcula los
retornos al 24-04-2026 (o la última fecha disponible si el Excel no llega
hasta esa fecha). Imprime los resultados para inspección manual.

Esto es útil para verificar que la lógica de _asof, los cálculos de ventana
y los manejos de bordes (fines de semana, festivos) funcionan bien, ANTES
de invertir en credenciales o conexión.
"""
from __future__ import annotations
from datetime import date
import sys

from src.config import get
from src.data import excel_legacy
from src.compute.returns import compute_returns


def run():
    cutoff = date(2026, 4, 24)
    print(f"\n{'='*72}")
    print(f"SMOKE TEST — Cálculo de retornos con datos del Excel legacy")
    print(f"Cierre: {cutoff.isoformat()}")
    print(f"{'='*72}\n")

    # Solo instrumentos cuya hoja histórica existe en el Excel.
    keys = ["sp500", "ipsa", "bcorpuf"]

    for key in keys:
        inst = get(key)
        try:
            series = excel_legacy.read_any(key)
        except Exception as e:
            print(f"[!] No se pudo leer '{key}': {e}\n")
            continue

        if series.empty:
            print(f"[!] '{key}': serie vacía.\n")
            continue

        print(f"--- {inst.display} ({inst.key}) ---")
        print(f"    Obs: {len(series)}, rango: {series.index.min()} → {series.index.max()}")

        row = compute_returns(inst, series, cutoff)
        if inst.is_rate:
            print(f"    Valor: {row.value:.2f}%")
            print(f"    Niveles fin de año: 2025={row.rate_2025}, "
                  f"2024={row.rate_2024}, 2023={row.rate_2023}")
        else:
            def fmt(x): return f"{x:+.2f}%" if x is not None else "—"
            print(f"    Valor: {row.value:,.2f}")
            print(f"    Sem: {fmt(row.week)}  Mes: {fmt(row.month)}  "
                  f"YTD: {fmt(row.ytd)}  1Y: {fmt(row.year)}")
        print()

    print("Smoke test completado. Revisa los números contra el informe original.\n")


if __name__ == "__main__":
    run()

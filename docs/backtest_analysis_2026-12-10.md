# Deep backtest: 7 metodologías vs índices, fondos y azar (2015-2024, PIT)

> **Caveat obligatorio**: fundamentales point-in-time con las empresas
> delisted incluidas en las señales, pero **sin precios de delisted**.
> El survivorship bias persiste en los retornos: los CAGR reales serían
> menores si incluyeran las empresas quebradas. No usar para decisiones
> de inversión. Ver §7.

## 1. Resumen de performance

| Estrategia | Tipo | CAGR | Sharpe | Sortino | Max DD | Alpha vs SPY | Beta | Hit rate | IC 95% CAGR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| graham_dodd | methodology | +0.0% | — | — | +0.0% | +0.0% | 0.00 | +0% | [+0.0%, +0.0%] |
| graham | methodology | +3.1% | 0.37 | 1.03 | -9.6% | -5.0% | 0.51 | +50% | [-1.6%, +8.3%] |
| buffett_clark | methodology | +10.9% | 0.55 | 3.88 | -8.9% | +0.6% | 0.66 | +90% | [+2.2%, +23.5%] |
| IWM | index | +12.0% | 0.73 | 3.39 | -13.3% | -2.9% | 0.95 | +80% | [+3.1%, +21.7%] |
| FAIRX | fund | +12.4% | 0.42 | 1.49 | -27.2% | -7.4% | 1.26 | +60% | [-3.2%, +30.1%] |
| marks | methodology | +12.9% | 1.31 | 25.43 | -2.0% | +0.4% | 0.80 | +80% | [+6.7%, +19.0%] |
| RSP | index | +13.2% | 1.59 | — | +0.0% | +2.9% | 0.66 | +100% | [+8.1%, +18.3%] |
| VTV | index | +13.4% | 1.59 | — | +0.0% | +3.9% | 0.60 | +100% | [+8.2%, +18.6%] |
| BRK-B | fund | +14.5% | 1.26 | 41.39 | -1.1% | +1.6% | 0.82 | +90% | [+7.6%, +21.7%] |
| QUAL | index | +14.6% | 1.58 | 16.46 | -2.8% | +0.5% | 0.90 | +90% | [+8.4%, +20.4%] |
| lynch_garp | methodology | +15.3% | 1.13 | 8.00 | -6.0% | +3.0% | 0.78 | +90% | [+7.0%, +24.0%] |
| buffett_classic | methodology | +15.5% | 1.16 | 5.10 | -9.6% | +5.9% | 0.61 | +90% | [+7.4%, +23.6%] |
| SPY | index | +15.7% | 1.63 | 11.09 | -4.5% | +0.0% | 1.00 | +90% | [+8.9%, +21.2%] |
| fisher_quantitative_subset | methodology | +20.3% | 1.27 | 14.86 | -4.3% | +3.6% | 1.06 | +90% | [+10.1%, +30.6%] |
| QQQ | index | +20.8% | 1.18 | 5.93 | -11.1% | -3.7% | 1.56 | +90% | [+9.0%, +31.5%] |
| random-5 | random | +13.6% ± +3.9% | — | — | — | — | — | — | [+7.1%, +20.7%] |
| random-20 | random | +13.7% ± +2.0% | — | — | — | — | — | — | [+10.6%, +16.7%] |
| random-tiers | random | +13.3% ± +3.0% | — | — | — | — | — | — | [+8.2%, +18.5%] |

> *Survivorship bias: las empresas delisted están en las señales pero no en los retornos; todo CAGR es optimista.*

Greenblatt no aparece: el motor rechaza su backtest histórico porque su
ranking es point-in-time (look-ahead). Ver §6.

## 2. Metodologías vs benchmarks

- Baten a **SPY** (+15.7%): **1/7**.
- Baten a **RSP** (+13.2%, equal-weight, la comparación justa): **3/7**.
- Baten a **BRK-B** (+14.5%): **3/7**.

## 3. Metodologías vs azar

La comparación crítica: si una metodología no bate a 20 tickers aleatorios
del mismo universo, el edge es indistinguible del ruido.

Los `random-*` muestran la distribución de 100 carteras por tamaño;
su intervalo es [p5, p95], no un bootstrap.

El t-stat usa la dispersión transversal de las carteras aleatorias (no
la incertidumbre temporal de la estrategia): con 100 paths es fácil
salir significativo por 1-2 pp. La lectura robusta es el IC bootstrap
de la tabla 1; el t-stat solo ordena, no demuestra.

> *Survivorship bias: las empresas delisted están en las señales pero no en los retornos; todo CAGR es optimista.*

| Estrategia | CAGR | Random-20 media | t-stat | p-value | ¿Edge? |
|---|---:|---:|---:|---:|---|
| fisher_quantitative_subset | +20.3% | +13.7% | 3.33 | 0.001 | sí |
| buffett_classic | +15.5% | +13.7% | 0.87 | 0.386 | no |
| lynch_garp | +15.3% | +13.7% | 0.77 | 0.438 | no |
| marks | +12.9% | +13.7% | -0.42 | 0.676 | no |
| buffett_clark | +10.9% | +13.7% | -1.42 | 0.157 | no |
| graham | +3.1% | +13.7% | -5.37 | 0.000 | peor |
| graham_dodd | +0.0% | +13.7% | -6.95 | 0.000 | peor |

> *Survivorship bias: las empresas delisted están en las señales pero no en los retornos; todo CAGR es optimista.*

## 4. Correlaciones (retornos anuales)

| | BRK-B | FAIRX | IWM | QQQ | QUAL | RSP | SPY | VTV | buffett_clark | buffett_classic | fisher_quantitative_subset | graham | graham_dodd | lynch_garp | marks | random-20 | random-tiers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BRK-B | 1.00 | -0.01 | 0.10 | 0.41 | 0.65 | 0.55 | 0.69 | 0.63 | 0.55 | 0.20 | 0.26 | 0.73 | — | 0.25 | 0.26 | 0.61 | 0.62 |
| FAIRX | -0.01 | 1.00 | 0.84 | 0.49 | 0.30 | 0.59 | 0.41 | 0.34 | 0.03 | 0.75 | 0.59 | 0.48 | — | 0.76 | 0.60 | 0.47 | 0.52 |
| IWM | 0.10 | 0.84 | 1.00 | 0.61 | 0.39 | 0.72 | 0.56 | 0.44 | -0.06 | 0.60 | 0.51 | 0.45 | — | 0.54 | 0.81 | 0.62 | 0.66 |
| QQQ | 0.41 | 0.49 | 0.61 | 1.00 | 0.91 | 0.50 | 0.85 | 0.26 | 0.42 | 0.49 | 0.87 | 0.49 | — | 0.64 | 0.68 | 0.45 | 0.48 |
| QUAL | 0.65 | 0.30 | 0.39 | 0.91 | 1.00 | 0.52 | 0.93 | 0.46 | 0.55 | 0.41 | 0.73 | 0.60 | — | 0.60 | 0.64 | 0.55 | 0.57 |
| RSP | 0.55 | 0.59 | 0.72 | 0.50 | 0.52 | 1.00 | 0.76 | 0.88 | -0.11 | 0.59 | 0.38 | 0.52 | — | 0.51 | 0.81 | 0.97 | 0.98 |
| SPY | 0.69 | 0.41 | 0.56 | 0.85 | 0.93 | 0.76 | 1.00 | 0.69 | 0.32 | 0.44 | 0.64 | 0.58 | — | 0.56 | 0.78 | 0.78 | 0.80 |
| VTV | 0.63 | 0.34 | 0.44 | 0.26 | 0.46 | 0.88 | 0.69 | 1.00 | -0.02 | 0.42 | 0.11 | 0.51 | — | 0.35 | 0.68 | 0.94 | 0.95 |
| buffett_clark | 0.55 | 0.03 | -0.06 | 0.42 | 0.55 | -0.11 | 0.32 | -0.02 | 1.00 | 0.25 | 0.45 | 0.72 | — | 0.40 | -0.04 | -0.05 | -0.02 |
| buffett_classic | 0.20 | 0.75 | 0.60 | 0.49 | 0.41 | 0.59 | 0.44 | 0.42 | 0.25 | 1.00 | 0.71 | 0.56 | — | 0.93 | 0.59 | 0.55 | 0.54 |
| fisher_quantitative_subset | 0.26 | 0.59 | 0.51 | 0.87 | 0.73 | 0.38 | 0.64 | 0.11 | 0.45 | 0.71 | 1.00 | 0.43 | — | 0.80 | 0.50 | 0.29 | 0.32 |
| graham | 0.73 | 0.48 | 0.45 | 0.49 | 0.60 | 0.52 | 0.58 | 0.51 | 0.72 | 0.56 | 0.43 | 1.00 | — | 0.63 | 0.39 | 0.54 | 0.58 |
| graham_dodd | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| lynch_garp | 0.25 | 0.76 | 0.54 | 0.64 | 0.60 | 0.51 | 0.56 | 0.35 | 0.40 | 0.93 | 0.80 | 0.63 | — | 1.00 | 0.57 | 0.48 | 0.49 |
| marks | 0.26 | 0.60 | 0.81 | 0.68 | 0.64 | 0.81 | 0.78 | 0.68 | -0.04 | 0.59 | 0.50 | 0.39 | — | 0.57 | 1.00 | 0.82 | 0.82 |
| random-20 | 0.61 | 0.47 | 0.62 | 0.45 | 0.55 | 0.97 | 0.78 | 0.94 | -0.05 | 0.55 | 0.29 | 0.54 | — | 0.48 | 0.82 | 1.00 | 0.99 |
| random-tiers | 0.62 | 0.52 | 0.66 | 0.48 | 0.57 | 0.98 | 0.80 | 0.95 | -0.02 | 0.54 | 0.32 | 0.58 | — | 0.49 | 0.82 | 0.99 | 1.00 |

> *Survivorship bias: las empresas delisted están en las señales pero no en los retornos; todo CAGR es optimista.*

## 5. Retornos por año

| Estrategia | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graham_dodd | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% |
| graham | +21.0% | +2.2% | -9.6% | +0.0% | +1.6% | +2.3% | +0.0% | +17.1% | +0.0% | +0.0% |
| buffett_clark | +15.6% | +21.1% | -8.9% | +2.4% | +4.0% | +8.6% | +7.1% | +67.9% | +0.4% | +6.1% |
| IWM | +45.9% | +10.4% | +3.0% | +10.7% | +37.3% | -10.9% | -2.7% | +5.0% | +14.8% | +17.7% |
| FAIRX | +66.3% | -20.8% | -8.1% | +23.0% | +60.2% | -12.9% | +0.2% | +16.0% | -5.5% | +41.7% |
| marks | +30.3% | +18.6% | +4.4% | +22.9% | +16.3% | -0.4% | -1.5% | +7.7% | +17.5% | +17.8% |
| RSP | +31.8% | +13.5% | +3.5% | +17.6% | +16.6% | +15.5% | +0.7% | +6.1% | +15.8% | +14.0% |
| VTV | +30.5% | +13.8% | +2.2% | +17.2% | +6.1% | +18.6% | +2.7% | +8.2% | +19.4% | +18.7% |
| BRK-B | +30.4% | +20.1% | +1.1% | +11.8% | +6.9% | +29.6% | -1.1% | +28.3% | +20.3% | +3.7% |
| QUAL | +21.4% | +18.6% | +3.9% | +25.5% | +16.1% | +9.6% | -2.8% | +28.6% | +18.9% | +10.1% |
| lynch_garp | +34.7% | +10.4% | +2.4% | +32.6% | +23.9% | +7.7% | +3.5% | +28.6% | -6.0% | +22.9% |
| buffett_classic | +37.5% | +18.4% | +1.8% | +26.1% | +25.5% | +11.5% | +5.4% | +18.6% | -9.6% | +27.2% |
| SPY | +27.9% | +17.6% | +3.7% | +25.4% | +18.5% | +13.3% | -4.5% | +22.7% | +23.9% | +13.1% |
| fisher_quantitative_subset | +25.2% | +25.6% | +4.7% | +35.1% | +47.8% | +12.5% | -4.3% | +39.8% | +4.6% | +22.9% |
| QQQ | +32.6% | +27.7% | +6.1% | +38.2% | +44.2% | +3.8% | -11.1% | +42.2% | +25.0% | +12.4% |

> *Survivorship bias: las empresas delisted están en las señales pero no en los retornos; todo CAGR es optimista.*

## 6. No disponibles

- **SEQUX**: no price history on Yahoo
- **greenblatt**: excluded by the engine: point-in-time ranking (look-ahead)

## 7. Limitaciones

1. **Survivorship bias en retornos**: las delisted tienen fundamentales
   pero no precios; se excluyen de los retornos. El CAGR real sería menor.
2. **10 años es corto**: una sola crisis (2020) en la muestra; el IC
   bootstrap refleja esa incertidumbre.
3. **Sin costes de transacción** (`tc_bps=0`): se aísla la señal.
4. **Sin impacto de mercado**: carteras pequeñas.
5. **Greenblatt excluido**: su ranking es point-in-time y el motor rechaza
   el backtest para evitar look-ahead.
6. **Precios de Yahoo**: pueden tener gaps o ajustes; el snapshot fija
   exactamente los usados.
7. **Reproducibilidad**: re-ejecutar con `--price-snapshot`.

## 8. Lectura honesta

- Mejor CAGR: **fisher_quantitative_subset** (+20.3%); mejor Sharpe: **marks** (1.31).
- Baten a SPY: **1/7**; a RSP: **3/7**; a BRK-B: **3/7**.
- Baten al azar (random-20, media +13.7%) con p<0.05: **1/7** (fisher_quantitative_subset).
- Todos estos CAGR están **inflados** por el survivorship bias: las
  empresas quebradas están en las señales pero no en los retornos. La
  comparación honesta es la de §3, no el ranking absoluto.
- Permanecen en cash todo el periodo (0%): **graham_dodd**. Sus reglas no seleccionaron ninguna cartera en 2015-2024.

## 9. Reproducibilidad

- Snapshot: `data/backtest_snapshots/deep_2026-12-10.json`
- Semilla: `42`; paths aleatorios: `100`.
- Dos ejecuciones con el mismo snapshot producen el mismo JSON.


---

---

---

---

---

---

---

## 10. Extensión 2009-2024 (16 años)

> **Caveat**: este sample **no captura 2008**. XBRL empieza en junio
> de 2009, así que la crisis de 2008 no está. Los regímenes de estrés
> aquí son la eurocrisis (2010-2011), China (2015-16), el Q4 de 2018 y
> el COVID (2020): correcciones, no crashes sistémicos. El survivorship
> bias en retornos persiste. Ver §10.8 y §7.

### 10.1 Performance total (2009-2024)

| Estrategia | Tipo | Años | CAGR | Sharpe | Max DD | Alpha vs SPY | Beta | IC 95% CAGR |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| graham_dodd | methodology | +0.0% | — | +0.0% | +0.0% | 0.00 | [+0.0%, +0.0%] |
| graham | methodology | +0.9% | 0.16 | -9.6% | -2.1% | 0.21 | [-1.5%, +4.0%] |
| FAIRX | fund | +8.2% | 0.30 | -27.3% | -12.7% | 1.47 | [-3.9%, +21.6%] |
| buffett_clark | methodology | +8.2% | 0.49 | -8.9% | +2.1% | 0.43 | [+2.3%, +16.2%] |
| marks | methodology | +9.0% | 0.93 | -5.4% | -0.0% | 0.63 | [+4.8%, +13.8%] |
| IWM | index | +11.1% | 0.65 | -19.4% | -5.6% | 1.17 | [+2.9%, +19.8%] |
| lynch_garp | methodology | +12.0% | 0.83 | -14.4% | +0.8% | 0.79 | [+4.9%, +19.3%] |
| BRK-B | fund | +12.4% | 0.91 | -13.7% | -0.7% | 0.92 | [+5.5%, +19.1%] |
| VTV | index | +12.6% | 1.24 | -9.5% | +1.3% | 0.79 | [+7.4%, +17.3%] |
| RSP | index | +12.8% | 1.12 | -13.7% | -0.4% | 0.92 | [+6.8%, +18.0%] |
| QUAL | index | +12.9% | 1.28 | -4.7% | — | — | [+7.1%, +18.7%] |
| buffett_classic | methodology | +13.2% | 1.07 | -9.6% | +4.2% | 0.63 | [+6.8%, +19.3%] |
| fisher_quantitative_subset | methodology | +14.0% | 0.81 | -21.6% | +0.1% | 0.98 | [+5.4%, +22.4%] |
| SPY | index | +14.2% | 1.32 | -9.2% | +0.0% | 1.00 | [+8.5%, +19.3%] |
| QQQ | index | +18.8% | 1.12 | -11.1% | -0.7% | 1.37 | [+10.1%, +27.2%] |

QUAL solo tiene 12 años (empieza en 2013); su CAGR no es comparable al
del resto y su alpha/beta no se calcula.

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.2 ¿Cambia el resultado con 6 años más? (2015-2024 vs 2009-2024)

| Metodología | CAGR 2015-24 | CAGR 2009-24 | Sharpe 2015-24 | Sharpe 2009-24 |
|---|---:|---:|---:|---:|
| graham | +1.5% | +0.9% | 0.21 | 0.16 |
| graham_dodd | +0.0% | +0.0% | — | — |
| buffett_classic | +15.2% | +13.2% | 1.14 | 1.07 |
| buffett_clark | +10.8% | +8.2% | 0.54 | 0.49 |
| fisher_quantitative_subset | +20.2% | +14.0% | 1.25 | 0.81 |
| lynch_garp | +16.5% | +12.0% | 1.14 | 0.83 |
| marks | +12.4% | +9.0% | 1.32 | 0.93 |

La columna 2015-24 se recalcula con el snapshot de 16 años; puede diferir
±1-2 pp del informe original porque Yahoo revisa los precios ajustados
entre snapshots. Dentro de un mismo snapshot la reproducción es exacta.

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.3 CAGR por régimen

| Estrategia | 2009-2011 | 2012-2014 | 2015-2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023-2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graham | +0.0% | +0.0% | +3.8% | +0.0% | +1.6% | +2.3% | +0.0% | +0.0% | +0.0% |
| graham_dodd | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% | +0.0% |
| buffett_classic | +13.7% | +6.4% | +18.5% | +26.1% | +25.5% | +11.5% | +5.4% | +15.7% | +7.2% |
| buffett_clark | +0.5% | +7.8% | +8.3% | +2.4% | +4.0% | +8.6% | +7.1% | +67.9% | +2.6% |
| fisher_quantitative_subset | +4.9% | +3.7% | +15.8% | +35.1% | +50.5% | +12.5% | -3.5% | +40.3% | +14.5% |
| lynch_garp | +7.7% | +2.3% | +15.1% | +32.6% | +33.3% | +7.7% | +6.8% | +28.6% | +7.7% |
| marks | +0.5% | +6.4% | +15.5% | +22.9% | +16.3% | -0.4% | -1.5% | +7.7% | +17.6% |
| SPY | +14.5% | +9.2% | +16.0% | +25.4% | +18.5% | +13.3% | -4.5% | +22.7% | +18.4% |
| RSP | +16.3% | +7.9% | +15.7% | +17.6% | +16.6% | +15.5% | +0.7% | +6.1% | +14.9% |
| QQQ | +17.0% | +14.4% | +21.6% | +38.2% | +44.2% | +3.8% | -11.1% | +42.2% | +18.5% |
| IWM | +16.4% | +3.1% | +18.4% | +10.7% | +37.3% | -10.9% | -2.7% | +5.0% | +16.2% |
| VTV | +14.1% | +8.3% | +14.9% | +17.2% | +6.1% | +18.6% | +2.7% | +8.2% | +19.1% |
| QUAL | — | +4.8% | +14.4% | +25.5% | +16.1% | +9.6% | -2.8% | +28.6% | +14.4% |
| BRK-B | +8.9% | +8.9% | +16.6% | +11.8% | +6.9% | +29.6% | -1.1% | +28.3% | +11.7% |
| FAIRX | +6.8% | -3.5% | +6.6% | +23.0% | +60.2% | -12.9% | +0.2% | +16.0% | +15.7% |

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.4 Upside / downside capture (periodo completo)

`>1` en downside significa caer más que SPY; `<1`, caer menos. El ratio
`up/down` mide asimetría: >1 favorable, <1 desfavorable.

| Estrategia | Upside | Downside | Ratio | Lectura |
|---|---:|---:|---:|---|
| graham | 0.07 | -0.00 | — | casi cash |
| graham_dodd | 0.00 | -0.00 | — | casi cash |
| buffett_classic | 0.91 | 0.29 | 3.18 | defensivo |
| buffett_clark | 0.56 | -0.59 | — | sube cuando SPY cae |
| fisher_quantitative_subset | 1.08 | 1.83 | 0.59 | neutral |
| lynch_garp | 0.86 | 0.55 | 1.55 | defensivo |
| marks | 0.63 | 0.51 | 1.23 | defensivo |
| SPY | 1.00 | 1.00 | 1.00 | neutral |
| RSP | 0.91 | 0.95 | 0.96 | defensivo |
| QQQ | 1.36 | 1.35 | 1.01 | neutral |
| IWM | 0.88 | 1.61 | 0.55 | asimetría desfavorable |
| VTV | 0.86 | 0.50 | 1.73 | defensivo |
| QUAL | — | — | — | — |
| BRK-B | 0.91 | 1.08 | 0.84 | asimetría desfavorable |
| FAIRX | 0.83 | 1.76 | 0.47 | asimetría desfavorable |

SPY solo tuvo **2 año(s) negativo(s)** en 16; el
downside capture es ilustrativo, no una estadística robusta.

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.5 t-stat vs random-20 por régimen

| Estrategia | 2009-2011 | 2012-2014 | 2015-2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023-2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graham | -5.77 | -2.88 | -4.50 | -3.67 | -1.50 | -2.44 | -0.15 | -1.08 | -2.90 |
| graham_dodd | -5.77 | -2.88 | -5.77 | -3.67 | -1.73 | -2.86 | -0.15 | -1.08 | -2.90 |
| buffett_classic | -1.02 | -0.76 | 0.40 | 1.46 | 1.82 | -0.78 | 1.06 | 1.16 | -1.61 |
| buffett_clark | -5.59 | -0.31 | -2.98 | -3.20 | -1.18 | -1.31 | 1.42 | 8.58 | -2.44 |
| fisher_quantitative_subset | -4.05 | -1.67 | -0.48 | 3.23 | 5.28 | -0.61 | -0.93 | 4.66 | -0.31 |
| lynch_garp | -3.11 | -2.13 | -0.74 | 2.74 | 2.89 | -1.48 | 1.35 | 2.99 | -1.52 |
| marks | -5.59 | -0.77 | -0.58 | 0.84 | 0.54 | -2.94 | -0.49 | 0.02 | 0.25 |

Un t-stat >2 en un régimen aislado no es evidencia robusta: son 1-4
observaciones por celda. Sirve para ver **dónde** aparece el edge, no
para certificarlo.

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.6 Contribución al CAGR total por régimen (puntos)

Cada celda es `growth_regimen^(1/N) - 1`, con N = años totales. Las
contribuciones se multiplican (no suman) y recomponen el CAGR total.

| Estrategia | 2009-2011 | 2012-2014 | 2015-2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023-2024 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graham | +0.00% | +0.00% | +0.70% | +0.00% | +0.10% | +0.14% | +0.00% | +0.00% | +0.00% | +0.9% |
| graham_dodd | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.0% |
| buffett_classic | +2.44% | +1.18% | +3.23% | +1.46% | +1.43% | +0.68% | +0.33% | +0.92% | +0.88% | +13.2% |
| buffett_clark | +0.10% | +1.42% | +1.51% | +0.15% | +0.24% | +0.52% | +0.43% | +3.29% | +0.32% | +8.2% |
| fisher_quantitative_subset | +0.91% | +0.68% | +2.79% | +1.90% | +2.59% | +0.74% | -0.22% | +2.14% | +1.71% | +14.0% |
| lynch_garp | +1.40% | +0.42% | +2.66% | +1.78% | +1.81% | +0.46% | +0.41% | +1.58% | +0.93% | +12.0% |
| marks | +0.10% | +1.17% | +2.74% | +1.30% | +0.95% | -0.03% | -0.10% | +0.47% | +2.05% | +9.0% |

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.7 ¿Protege Graham en las correcciones?

| Ventana | CAGR Graham | CAGR SPY | ¿Bate a SPY? | t-stat vs random |
|---|---:|---:|---|---:|
| 2010-2012 (euro) | +0.0% | +13.7% | no | -5.36 |
| 2015-2016 (China) | +11.2% | +22.6% | no | -3.34 |
| 2018 (Q4) | +0.0% | +25.4% | no | -3.67 |
| 2020 (COVID) | +2.3% | +13.3% | no | -2.44 |

> *Survivorship bias: delisted en señales, no en retornos. 2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*

### 10.8 Conclusión de la extensión

- Con 16 años, baten a random-20 con p<0.05: **0/7**.
- Quedan **significativamente por debajo** del azar: **4/7** (graham, graham_dodd, buffett_clark, marks).
- Baten a SPY: **0/7**; a RSP: **2/7**; a BRK-B: **2/7**.
- Graham batió a SPY en **0/4** ventanas de corrección.
- Mayor contribución de Fisher: **2015-2017** con +2.79% de un CAGR total de +14.0% (~20% del total).
- Fisher pasó de +20.2% (2015-24) a +14.0% (2009-24): su edge no sobrevive a la extensión.
- La lectura honesta sigue siendo la misma: **el edge es frágil**.
  Con más años aparecen más matices, pero no un generador de alpha
  estable. Y el survivorship bias infla todos los CAGR.

### 10.9 Reproducibilidad

- Snapshot: `data/backtest_snapshots/deep_2026-12-10_15y.json`
- Replay con `--price-snapshot`: JSON idéntico (0 diferencias).


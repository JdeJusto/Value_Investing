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


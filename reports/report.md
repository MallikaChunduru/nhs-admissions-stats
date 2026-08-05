# Hospital admissions statistical report

Generated 2026-08-05 21:23 UTC by nhs-stats.

**Data: SIMULATION.** Seeded synthetic generator (seed 42), 155,878 admissions, 8 providers, 156 weeks. No real patients or NHS organisations.

Small-number suppression: counts below 5 are shown as <5, standard practice for health data.

## KPI summary (whole period, from the governed semantic layer)

| KPI | value | owner |
| --- | --- | --- |
| Emergency admission rate | 63.9% | mallika.chunduru |
| Mean length of stay | 5.04 days | mallika.chunduru |
| Median length of stay | 3.80 days | mallika.chunduru |
| 28 day readmission rate | 12.5% | mallika.chunduru |
| Bed occupancy proxy | 0.999 (median weekly) | mallika.chunduru |
| Weekend admission share | 22.6% | mallika.chunduru |

KPI caveats, from kpis/definitions.yml:

* Emergency admission rate: The denominator includes elective activity, so a fall in elective admissions raises this rate without any change in emergency demand.
* Mean length of stay: Length of stay is heavily right skewed, so the mean is pulled up by a small number of long stayers. Read it next to the median.
* Median length of stay: Medians do not aggregate. The median of weekly medians is not the monthly median, always recompute from record level at the target grain.
* 28 day readmission rate: The 28 day window right censors the last four weeks of the series.
* 28 day readmission rate: Not case mix adjusted. Do not rank providers on the raw rate, use the funnel plot which accounts for denominator size and overdispersion.
* Bed occupancy proxy: A proxy only. It books all bed days into the admission week and ignores transfers, so values can exceed 1 in surge weeks.
* Bed occupancy proxy: Only valid at provider grain because beds is a provider attribute.
* Weekend admission share: A uniform week would give 2 in 7, about 28.6 percent. Compare against that baseline, not against zero.

## Emergency admission rate, last 8 weeks by provider

| period | P01 | P02 | P03 | P04 | P05 | P06 | P07 | P08 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2025-02-03 | 73.2% | 68.8% | 65.4% | 58.2% | 68.2% | 56.1% | 65.9% | 58.3% |
| 2025-02-10 | 64.8% | 67.5% | 65.8% | 61.3% | 67.7% | 59.7% | 62.3% | 62.0% |
| 2025-02-17 | 66.1% | 74.3% | 65.5% | 68.9% | 63.4% | 59.9% | 62.9% | 60.0% |
| 2025-02-24 | 63.0% | 65.8% | 63.5% | 63.0% | 73.6% | 64.9% | 64.5% | 67.3% |
| 2025-03-03 | 64.2% | 74.5% | 64.5% | 60.0% | 59.5% | 67.3% | 65.5% | 61.1% |
| 2025-03-10 | 58.3% | 69.0% | 67.0% | 61.4% | 67.1% | 70.6% | 64.8% | 66.7% |
| 2025-03-17 | 67.2% | 69.2% | 68.4% | 64.6% | 77.1% | 58.9% | 65.5% | 58.9% |
| 2025-03-24 | 67.0% | 65.1% | 63.7% | 64.3% | 53.2% | 63.1% | 68.6% | 66.9% |

## Trend by provider (STL + Mann-Kendall + Sen slope)

| provider | call | sen_slope_per_week | relative_change | mk_p_value |
| --- | --- | --- | --- | --- |
| P01 | no material trend | -0.003 | -0.4% | 1.52e-01 |
| P02 | no material trend | 0.015 | +2.6% | 3.11e-06 |
| P03 | increasing | 0.82 | +67.7% | 1.48e-64 |
| P04 | no material trend | -0.004 | -0.6% | 3.84e-04 |
| P05 | increasing | 0.196 | +44.6% | 3.73e-36 |
| P06 | no material trend | -0.015 | -1.5% | 2.63e-03 |
| P07 | no material trend | -0.017 | -2.0% | 1.76e-14 |
| P08 | no material trend | 0.028 | +3.3% | 4.02e-18 |

![STL decomposition for P03](figures/stl_P03.png)

Assumptions and caveats:

* STL assumes a regular weekly series with seasonal period 52 and needs at least two full cycles; shorter series are rejected rather than guessed at.
* Mann-Kendall assumes independent observations. Positive autocorrelation inflates the false positive rate. We test the deseasonalized series, which removes the main autocorrelation source here, but no variance correction (for example Hamed-Rao) is applied, so p values on strongly autocorrelated residuals are optimistic.
* Sen's slope is the median pairwise slope in admissions per week and is only meaningful for an approximately monotonic trend.
* Direction calls combine statistical and practical significance: because the smoothed series makes p values collapse to zero even for tiny drifts, a trend is only called when the Sen slope also implies at least min_relative_change total change over the window.

## Level-shift changepoints by provider (binary segmentation)

| provider | week | mean_before | mean_after |
| --- | --- | --- | --- |
| P01 | 2022-10-24 | 117.3 | 128.7 |
| P01 | 2023-03-20 | 137.1 | 127.1 |
| P01 | 2023-09-18 | 117.9 | 130 |
| P02 | 2022-09-05 | 85.9 | 95.2 |
| P03 | 2022-10-10 | 127.9 | 164 |
| P03 | 2023-10-09 | 151.6 | 224.6 |
| P03 | 2024-10-21 | 206.7 | 266.7 |
| P04 | 2024-11-04 | 116.8 | 131 |
| P05 | 2024-01-15 | 58.9 | 81.6 |
| P05 | 2024-03-11 | 90.5 | 74.2 |
| P05 | 2024-10-21 | 77.5 | 88.9 |
| P06 | 2022-10-17 | 133.6 | 149.5 |
| P06 | 2023-03-27 | 163.7 | 146.3 |
| P06 | 2024-12-09 | 143.1 | 164.4 |
| P07 | 2023-10-16 | 124.2 | 137.9 |
| P07 | 2024-04-29 | 127.7 | 117.8 |
| P07 | 2024-10-28 | 125.8 | 140.9 |
| P08 | 2022-10-31 | 118.7 | 132.4 |
| P08 | 2023-02-27 | 145.9 | 130.2 |
| P08 | 2024-09-30 | 126.7 | 141.7 |

Assumptions and caveats:

* Piecewise constant mean model: gradual drifts are not detected as shifts.
* Mean shifts only; variance changes are invisible to this method.
* Noise variance is estimated from first differences, so strong seasonality should be removed before detection.
* BIC-like penalty: shifts near the noise floor are deliberately ignored.

## Bed days, first year vs last year: volume, mix, rate decomposition

| component | value |
| --- | --- |
| plan total (bed days) | 2.491e+05 |
| actual total (bed days) | 2.77e+05 |
| total variance | 2.796e+04 |
| volume effect | 2.808e+04 |
| mix effect | 453.3 |
| rate effect | -581 |
| reconciliation residual | -3.64e-11 |

Assumptions and caveats:

* Metric must decompose as segment volume times segment rate.
* Segments absent from one side enter with zero volume on that side.
* Rate effects are weighted by actual volumes and mix effects are priced at plan rates, one standard convention among several.
* Components must reconcile to the total variance exactly; the test suite enforces a residual below 1e-9.

## Weekday and month effects (Poisson GLM with trend control)

Rate ratios vs Monday, 95 percent CIs:

| level | rate_ratio | ci_low | ci_high | p_value |
| --- | --- | --- | --- | --- |
| Tue | 0.9701 | 0.9533 | 0.9871 | 0.0006 |
| Wed | 0.9351 | 0.9188 | 0.9517 | 0 |
| Thu | 0.9195 | 0.9034 | 0.9359 | 0 |
| Fri | 0.8787 | 0.8631 | 0.8946 | 0 |
| Sat | 0.6991 | 0.6859 | 0.7126 | 0 |
| Sun | 0.6721 | 0.6593 | 0.6852 | 0 |

Rate ratios vs January, 95 percent CIs:

| level | rate_ratio | ci_low | ci_high | p_value |
| --- | --- | --- | --- | --- |
| 2 | 0.9866 | 0.964 | 1.01 | 0.2537 |
| 3 | 0.9315 | 0.9103 | 0.9532 | 0 |
| 4 | 0.8938 | 0.8723 | 0.9158 | 0 |
| 5 | 0.8474 | 0.8272 | 0.8681 | 0 |
| 6 | 0.7919 | 0.7726 | 0.8117 | 0 |
| 7 | 0.7716 | 0.7529 | 0.7908 | 0 |
| 8 | 0.8274 | 0.8078 | 0.8475 | 0 |
| 9 | 0.8455 | 0.8255 | 0.8661 | 0 |
| 10 | 0.8986 | 0.8779 | 0.9198 | 0 |
| 11 | 0.9495 | 0.9278 | 0.9718 | 0 |
| 12 | 0.9859 | 0.9638 | 1.008 | 0.22 |

Pearson dispersion: weekday model 1.95, month model 3.82 (flagged if above 1.5: weekday True, month True).

Assumptions and caveats:

* Poisson GLM confidence intervals are too narrow when daily counts are overdispersed; the Pearson dispersion is reported and flagged above 1.5.
* A linear time index absorbs slow trend, but one-off events (strikes, holidays) still contaminate the seasonal contrasts.
* Days are treated as independent observations.
* Month effects on short series are confounded with trend: with under two full years, month and calendar time are nearly collinear.

## 28 day readmission funnel by provider

| provider_code | numerator | denominator | rate | outside_998 |
| --- | --- | --- | --- | --- |
| P01 | 2323 | 19751 | 0.118 | False |
| P02 | 1566 | 14646 | 0.107 | False |
| P03 | 3364 | 29275 | 0.115 | False |
| P04 | 2112 | 18517 | 0.114 | False |
| P05 | 1308 | 10619 | 0.123 | False |
| P06 | 2515 | 22872 | 0.110 | False |
| P07 | 3691 | 19959 | 0.185 | True |
| P08 | 2669 | 20239 | 0.132 | False |

Pooled rate 0.125, overdispersion phi 31.77. Outside 99.8 percent limits after adjustment: ['P07'].

![Readmission funnel](figures/funnel_readmission.png)

Assumptions and caveats:

* No case mix adjustment: a flagged provider may simply serve a different population.
* Limits assume independent binary outcomes within each provider.
* Overdispersion is handled multiplicatively from winsorized z scores (10 percent in each tail), a conventional but not optimal choice.
* The pooled rate treats all providers as one system; if the system itself is failing, being inside the funnel is no comfort.

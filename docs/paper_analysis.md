# Paper analysis: kernel against plain Geant4

Production of 27 to 28 November 2026 (`studies/paper/produce.py`, `analyse.py`).
Numbers per configuration are also in `studies/paper/paper_summary.json`.

!!! note
    Found on 28 November 2026: the Geant4 standard list of the "matched"
    comparison has Rayleigh scattering, the kernel had none. The matched
    comparison was repeated with Rayleigh scattering off, and the kernel has
    an option for it now: [Rayleigh scattering](rayleigh.md). Single site,
    matched, both samples: 0.998 ± 0.005 at 1 MeV, 0.990 ± 0.004 at 1.5 MeV.
    The numbers below are those of the first production.

## Results on the cluster (29 November 2026)

Same geometry and selection, more primaries (STBC; runs stbc:000017 to 000026),
code at 3122618, Rayleigh scattering off in the matched Geant4 runs, kernel
sites clustered in the realistic comparison. Kernel / plain Geant4:

| | plain / kernel primaries | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- | --- |
| 1.5 MeV, matched | 4×10⁹ / 10⁸ | 1.0033 ± 0.0029 | 0.982 ± 0.010 | 1.009 ± 0.041 |
| 1.0 MeV, matched | 2×10⁹ / 10⁸ | 0.9989 ± 0.0054 | 0.998 ± 0.014 | 1.045 ± 0.045 |
| 1.5 MeV, realistic, method of the paper | 2×10⁹ / 10⁸ | 0.9963 ± 0.0040 | 0.950 ± 0.013 | 0.909 ± 0.053 |
| the same with Doppler broadening | 2×10⁹ / 5×10⁷ | 1.0009 ± 0.0041 | 0.966 ± 0.013 | 0.940 ± 0.055 |
| the same with Doppler and electrons above 10 keV followed (laptop kernel run) | 2×10⁹ / 10⁷ | 1.0031 ± 0.0049 | 0.980 ± 0.014 | 0.972 ± 0.057 |

- **Matched: the method is unbiased within 0.3 % (one site) and 1 % (two
  sites).** The single-site value 0.990 ± 0.004 at 1.5 MeV of the first
  production (below) was a fluctuation.
- **Realistic: the method of the first paper is 5 % low for two sites**
  (3.7 standard deviations), and fine for one site. The difference is the
  physics that Geant4 Livermore has and free Compton kinematics with local
  deposits has not: shell binding with Doppler broadening (+1.6 %) and the
  transport of the electrons, mainly bremsstrahlung (+0.8 %). With both
  options the kernel agrees for 1, 2 and 3 sites.
- Acceleration factor per primary (matched): 673, 7030 and 78 900 for 1, 2, 3
  sites at 1.5 MeV. CPU time per primary on the same worker: plain Geant4
  5.2×10⁻⁵ s, kernel 7.7×10⁻⁵ s (three classes), so the gain in CPU time is
  the acceleration factor divided by 1.5.

## Set-up

Geometry and selection of JCAP 03 (2021) 071: bare LXe cylinder R = 65 cm,
h = 150 cm, 3.0 g/cm³; fiducial volume (FV) R = 57 cm, h = 134 cm; gammas of 1
and 1.5 MeV from the cylinder surface, isotropic. Selection: all sites inside
the FV, no energy in the xenon outside it, summed deposit 0 to 250 keV. Split
by the number of sites.

| Name | Plain Geant4 (10⁹ primaries) | Kernel (2×10⁷ primaries, 10 runs) |
| --- | --- | --- |
| matched | standard electromagnetic physics; sites = interactions of the primary gamma, secondaries stopped | cross-sections of that list, Klein-Nishina without S(x), window 0 to 250 keV in the sampling |
| realistic | Livermore, everything followed, real deposits clustered within 3 mm | method of the paper: Klein-Nishina × S(x), deposits local |
| realistic + Doppler | the same Geant4 runs | as above, with shell binding and Doppler broadening (`/fastmc/gamma/doppler true`) |

"Matched" tests the method: the two sides have the same physics, so a
difference is an error. "Realistic" shows what the method of the paper leaves
out.

Columns: c² = ⟨x²⟩/⟨x⟩² − 1 with x the summed weight of the selected events of
one primary; for plain Geant4 c² = (1 − R)/R. Acceleration factor α =
c²(plain) / c²(kernel): the ratio of the numbers of primaries for the same
relative error. Time per primary is about the same on both sides, so α is also
the gain in computing time.

## Summary

Kernel / plain Geant4:

| | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- |
| 1 MeV, matched | 0.996 ± 0.008 | 1.013 ± 0.020 | 0.945 ± 0.054 |
| 1.5 MeV, matched | 0.988 ± 0.006 | 0.974 ± 0.019 | 1.060 ± 0.087 |
| 1 MeV, realistic | 0.977 ± 0.007 | 1.011 ± 0.020 | 1.070 ± 0.067 |
| 1.5 MeV, realistic | 0.986 ± 0.006 | 1.003 ± 0.020 | 1.046 ± 0.089 |
| 1 MeV, realistic + Doppler | 0.981 ± 0.008 | 1.029 ± 0.020 | 1.105 ± 0.069 |
| 1.5 MeV, realistic + Doppler | 0.989 ± 0.006 | 1.019 ± 0.020 | 1.083 ± 0.092 |

Acceleration factor:

| | 1 site | 2 sites | 3 sites |
| --- | --- | --- | --- |
| 1 MeV, matched | 736 ± 6 | 4351 ± 88 | 24 500 ± 1400 |
| 1.5 MeV, matched | 662 ± 4 | 6977 ± 137 | 82 800 ± 6900 |
| 1 MeV, realistic | 697 ± 6 | 4320 ± 86 | 28 500 ± 1800 |
| 1.5 MeV, realistic | 652 ± 4 | 7285 ± 146 | 85 700 ± 7300 |
| 1 MeV, realistic + Doppler | 493 ± 4 | 2021 ± 42 | 8800 ± 560 |
| 1.5 MeV, realistic + Doppler | 453 ± 3 | 3299 ± 67 | 25 100 ± 2200 |

The errors of the ratios are those of plain Geant4: 10⁹ plain primaries give
17 000 to 32 000 single-site events, 2600 double-site and 140 to 300
triple-site events. The kernel error is 4 to 30 times smaller with 50 times
fewer primaries.

## Reading

- **Two and three sites**: all twelve ratios agree with 1 within 1.7 standard
  deviations.
- **One site**: all six ratios are below 1, by 0.4 to 2.3 %. Matched physics:
  −0.5 and −2.1 standard deviations; combined 0.991 ± 0.005. This is the one
  place where the matched comparison is not clean. The automated test of step 5
  (larger fiducial volume, matched physics) shows no such offset: nine
  comparisons, rms of difference / error 1.05. So the difference, if real, is
  tied to the low-deposit window or to the long path through the xenon (8 cm
  to the FV). Open.
- **Realistic, one site**: 0.977 ± 0.007 and 0.986 ± 0.006. Possible causes
  on top of the above: Rayleigh scattering (Geant4 has it, the kernel not),
  electron transport out of the site, fluorescence. The run without Rayleigh
  scattering (next section) does not decide it.
- **Lowest deposits, one site**: in the bin 0 to 10 keV the kernel without
  the Doppler option is 9 % below Geant4 Livermore (1.5 MeV: 1.10×10⁻⁶ against
  (1.20 ± 0.03)×10⁻⁶, see the plots). With the option it is 1.17×10⁻⁶. This is
  the shell-binding effect of [study V3](physics_gamma.md): a bound electron
  takes at least its binding energy. It is 0.3 % of the rate in the full
  window.
- **Doppler option** moves the single-site ratio by +0.4 % only: in a window
  as wide as 0 to 250 keV shell binding and Doppler broadening matter little.
  The option costs a factor 1.4 to 3.4 in α, because the angle range has to be
  widened and events outside the window are dropped (fraction of primaries
  with an event falls from 0.30 to 0.21, 0.12 and 0.06).
- **Acceleration factor** grows steeply with the number of sites: at 1.5 MeV
  660, 7000 and 83 000. The first paper quoted about 1800 for single scatters
  at 1.5 MeV; the exact definition gives 660, also with the Python code of
  that paper (666).
- **Error estimate**: variance of the variance below 2×10⁻⁴ everywhere,
  largest single primary below 3×10⁻⁴ of the sum, c² stable after 10 % of the
  primaries. The spread of ten independent runs agrees with the estimated
  error (ratios 0.7 to 1.5; for ten runs 0.55 to 1.45 is the 95 % range). The
  same seeds were used for the two energies and for the three configurations,
  so the ratios of the two energies are not independent: the value 1.5 for the
  Doppler single-site set appears at both energies and is one fluctuation, not
  two.

## Rayleigh scattering

Extra plain Geant4 run at 1 MeV, Livermore, real deposits, Rayleigh scattering
switched off, 5×10⁸ primaries.

| sites | Geant4 without Rayleigh | Geant4 with / without | kernel (paper method) / without | kernel (Doppler) / without |
| --- | --- | --- | --- | --- |
| 1 | (1.867 ± 0.019)×10⁻⁵ | 1.008 ± 0.013 | 0.985 ± 0.010 | 0.989 ± 0.010 |
| 2 | (2.718 ± 0.074)×10⁻⁶ | 0.986 ± 0.033 | 0.997 ± 0.027 | 1.015 ± 0.028 |
| 3 | (2.72 ± 0.23)×10⁻⁷ | 0.95 ± 0.10 | 1.02 ± 0.09 | 1.05 ± 0.09 |

Not conclusive. Rayleigh scattering changes the single-site rate by
+0.8 ± 1.3 %: the effect is below about 2 % and this run cannot tell whether
it explains the 2 % of the realistic comparison. Against Geant4 without
Rayleigh scattering the kernel is at 0.985 ± 0.010. A decision at the 0.5 %
level needs about 4×10⁹ plain primaries per configuration (20 hours on 8
cores), or a selection in which plain Geant4 is cheaper.


## Edge effects in the paper selection

Preset `shielded` (5 mm PTFE, 2 cm steel vessel, 50 cm water), 1 MeV gammas
from the steel, FV R = 57 cm, h = 134 cm, deposit 0 to 250 keV. Kernel with
scatters in passive materials (2×10⁶ primaries) against the kernel at the
emission point only (10⁶ primaries). No plain Geant4 here: it would need of
the order of 10¹⁰ primaries.

| sites | rate per primary, full | emission point only / full | acceleration factor |
| --- | --- | --- | --- |
| 1 | (1.526 ± 0.008)×10⁻⁵ | 0.543 | 1190 |
| 2 | (3.743 ± 0.021)×10⁻⁶ | 0.323 | 4140 |

Share of the single-site rate by the material of the last scatter before the
xenon: steel 38 %, PTFE 5 %, water 3 %; no scatter 54 %. The kernel is called
7.0 times per primary and class. The method is checked against plain Geant4
in this geometry with a larger FV ([Passive materials](passive.md)).

## Tables per configuration

### 1 MeV, matched physics (Geant4 standard, sites = gamma interactions; kernel without S(x))

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.7405e-05 ± 3.4e-08 | 1.7474e-05 ± 1.3e-07 | 0.996 ± 0.008 | -0.50 | 17474 | 77.8 | 5.723e+04 | 736 ± 6 |
| 2 | 2.6704e-06 ± 5.6e-09 | 2.6360e-06 ± 5.1e-08 | 1.013 ± 0.020 | +0.67 | 2636 | 87.2 | 3.794e+05 | 4351 ± 88 |
| 3 | 2.9004e-07 ± 7.5e-10 | 3.0700e-07 ± 1.8e-08 | 0.945 ± 0.054 | -0.97 | 307 | 132.8 | 3.257e+06 | 24523 ± 1413 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.304 | 0.0418 | 2.3e-05 | 1.6e-05 | 78.8, 77.8, 77.8 |
| 2 | 0.304 | 0.0373 | 3.8e-05 | 2.7e-05 | 87.3, 87.0, 87.2 |
| 3 | 0.304 | 0.0246 | 7.7e-05 | 6.2e-05 | 132.5, 132.8, 132.8 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 0.92 | 66.2 | 77.8 | -0.40, 0.68 |
| 2 | 1.04 | 96.1 | 87.2 | +0.63, 0.71 |
| 3 | 0.95 | 121.3 | 132.8 | -0.96, 0.97 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 29.3 µs, kernel (3 classes, CSV output) 32.3 µs.


![Spectra and positions, 1 MeV, matched](img/paper_matched_1MeV.png)


### 1 MeV, realistic physics (Geant4 Livermore, real deposits clustered; kernel = method of the paper)

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.8393e-05 ± 3.6e-08 | 1.8832e-05 ± 1.4e-07 | 0.977 ± 0.007 | -3.09 | 18832 | 76.1 | 5.310e+04 | 697 ± 6 |
| 2 | 2.7111e-06 ± 5.6e-09 | 2.6810e-06 ± 5.2e-08 | 1.011 ± 0.020 | +0.58 | 2681 | 86.3 | 3.730e+05 | 4320 ± 86 |
| 3 | 2.7701e-07 ± 7.2e-10 | 2.5900e-07 ± 1.6e-08 | 1.070 ± 0.067 | +1.12 | 259 | 135.4 | 3.861e+06 | 28520 ± 1787 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.304 | 0.0427 | 2.3e-05 | 1.5e-05 | 77.1, 76.1, 76.1 |
| 2 | 0.304 | 0.0377 | 3.8e-05 | 2.7e-05 | 86.4, 86.2, 86.3 |
| 3 | 0.304 | 0.0241 | 7.8e-05 | 6.4e-05 | 135.1, 135.3, 135.4 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 0.92 | 65.2 | 76.1 | -2.46, 2.52 |
| 2 | 1.05 | 96.8 | 86.3 | +0.55, 0.64 |
| 3 | 0.95 | 122.1 | 135.4 | +1.11, 1.12 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 37.6 µs, kernel (3 classes, CSV output) 34.0 µs.


![Spectra and positions, 1 MeV, realistic](img/paper_realistic_1MeV.png)


### 1 MeV, realistic physics (Geant4 Livermore, real deposits clustered; kernel with shell binding and Doppler broadening)

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.8473e-05 ± 4.3e-08 | 1.8832e-05 ± 1.4e-07 | 0.981 ± 0.008 | -2.50 | 18832 | 107.8 | 5.310e+04 | 493 ± 4 |
| 2 | 2.7600e-06 ± 8.4e-09 | 2.6810e-06 ± 5.2e-08 | 1.029 ± 0.020 | +1.51 | 2681 | 184.6 | 3.730e+05 | 2021 ± 42 |
| 3 | 2.8614e-07 ± 1.3e-09 | 2.5900e-07 ± 1.6e-08 | 1.105 ± 0.069 | +1.68 | 259 | 437.2 | 3.861e+06 | 8832 ± 560 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.215 | 0.0428 | 3.5e-05 | 2.1e-05 | 109.2, 108.1, 107.8 |
| 2 | 0.126 | 0.0428 | 6.9e-05 | 5.3e-05 | 183.2, 184.7, 184.6 |
| 3 | 0.061 | 0.0372 | 2.2e-04 | 1.6e-04 | 435.5, 438.3, 437.2 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 1.50 | 243.5 | 107.8 | -1.86, 2.12 |
| 2 | 0.78 | 112.7 | 184.6 | +1.36, 1.40 |
| 3 | 1.12 | 550.9 | 437.2 | +1.63, 1.65 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 37.6 µs, kernel (3 classes, CSV output) 43.7 µs.


![Spectra and positions, 1 MeV, doppler](img/paper_doppler_1MeV.png)


### 1.5 MeV, matched physics (Geant4 standard, sites = gamma interactions; kernel without S(x))

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3.0989e-05 ± 4.8e-08 | 3.1368e-05 ± 1.8e-07 | 0.988 ± 0.006 | -2.06 | 31368 | 48.2 | 3.188e+04 | 662 ± 4 |
| 2 | 2.6286e-06 ± 4.3e-09 | 2.6980e-06 ± 5.2e-08 | 0.974 ± 0.019 | -1.33 | 2698 | 53.1 | 3.706e+05 | 6977 ± 137 |
| 3 | 1.5581e-07 ± 3.2e-10 | 1.4700e-07 ± 1.2e-08 | 1.060 ± 0.087 | +0.73 | 147 | 82.1 | 6.803e+06 | 82849 ± 6852 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.304 | 0.0670 | 1.4e-05 | 9.0e-06 | 48.6, 48.2, 48.2 |
| 2 | 0.304 | 0.0608 | 2.3e-05 | 1.5e-05 | 53.2, 53.1, 53.1 |
| 3 | 0.304 | 0.0396 | 4.9e-05 | 3.7e-05 | 83.1, 82.3, 82.1 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 0.86 | 36.0 | 48.2 | -1.62, 1.70 |
| 2 | 1.01 | 55.3 | 53.1 | -1.29, 1.32 |
| 3 | 1.25 | 129.7 | 82.1 | +0.72, 0.73 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 27.3 µs, kernel (3 classes, CSV output) 35.8 µs.


![Spectra and positions, 1.5 MeV, matched](img/paper_matched_1.5MeV.png)


### 1.5 MeV, realistic physics (Geant4 Livermore, real deposits clustered; kernel = method of the paper)

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3.1902e-05 ± 4.9e-08 | 3.2351e-05 ± 1.8e-07 | 0.986 ± 0.006 | -2.41 | 32351 | 47.4 | 3.091e+04 | 652 ± 4 |
| 2 | 2.5942e-06 ± 4.2e-09 | 2.5870e-06 ± 5.1e-08 | 1.003 ± 0.020 | +0.14 | 2587 | 53.1 | 3.865e+05 | 7285 ± 146 |
| 3 | 1.4434e-07 ± 3.0e-10 | 1.3800e-07 ± 1.2e-08 | 1.046 ± 0.089 | +0.54 | 138 | 84.6 | 7.246e+06 | 85678 ± 7313 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.304 | 0.0680 | 1.4e-05 | 8.8e-06 | 47.8, 47.5, 47.4 |
| 2 | 0.304 | 0.0609 | 2.3e-05 | 1.5e-05 | 53.1, 53.0, 53.1 |
| 3 | 0.304 | 0.0385 | 5.1e-05 | 3.8e-05 | 85.6, 84.7, 84.6 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 0.86 | 35.8 | 47.4 | -1.88, 1.96 |
| 2 | 1.03 | 57.0 | 53.1 | +0.14, 0.28 |
| 3 | 1.24 | 131.5 | 84.6 | +0.54, 0.55 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 33.8 µs, kernel (3 classes, CSV output) 36.6 µs.


![Spectra and positions, 1.5 MeV, realistic](img/paper_realistic_1.5MeV.png)


### 1.5 MeV, realistic physics (Geant4 Livermore, real deposits clustered; kernel with shell binding and Doppler broadening)

Plain Geant4: 1.000e+09 primaries. Kernel: 2.000e+07 primaries.

| sites | kernel | plain Geant4 | kernel / Geant4 | difference / error | Geant4 events | c² kernel | c² plain | acceleration factor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3.2007e-05 ± 5.9e-08 | 3.2351e-05 ± 1.8e-07 | 0.989 ± 0.006 | -1.82 | 32351 | 68.3 | 3.091e+04 | 453 ± 3 |
| 2 | 2.6357e-06 ± 6.4e-09 | 2.5870e-06 ± 5.1e-08 | 1.019 ± 0.020 | +0.95 | 2587 | 117.2 | 3.865e+05 | 3299 ± 67 |
| 3 | 1.4939e-07 ± 5.7e-10 | 1.3800e-07 ± 1.2e-08 | 1.083 ± 0.092 | +0.97 | 138 | 289.1 | 7.246e+06 | 25065 ± 2150 |

Kernel diagnostics:

| sites | fraction of primaries with event | weight efficiency | largest share | variance of the variance | c² after 10 %, 50 %, 100 % of the primaries |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.212 | 0.0681 | 1.9e-05 | 1.3e-05 | 68.8, 68.4, 68.3 |
| 2 | 0.122 | 0.0692 | 4.5e-05 | 3.1e-05 | 117.6, 117.3, 117.2 |
| 3 | 0.058 | 0.0590 | 1.7e-04 | 1.1e-04 | 284.5, 288.5, 289.1 |

Ten independent kernel runs (as in the first paper):

| sites | spread of the 10 rates / mean estimated error | c² from the spread | c² from the scores | pulls of the 10 runs against Geant4: mean, rms |
| --- | --- | --- | --- | --- |
| 1 | 1.52 | 160.0 | 68.3 | -1.33, 1.69 |
| 2 | 0.67 | 52.5 | 117.2 | +0.89, 0.92 |
| 3 | 1.37 | 544.0 | 289.1 | +0.96, 0.98 |

Wall time per primary, including start-up, 8 runs in parallel on the same machine: plain Geant4 33.8 µs, kernel (3 classes, CSV output) 44.5 µs.

![Spectra and positions, 1.5 MeV, doppler](img/paper_doppler_1.5MeV.png)


## Reproduce

```
python studies/paper/produce.py <build>/examples/detector/detector <source>/data <output directory>
python studies/paper/produce.py <build>/examples/detector/detector <source>/data <output directory> --doppler
python studies/paper/analyse.py <output directory> <plot directory> --energies 1.0 1.5
```

About 5 hours on 8 cores; the event files take tens of GB.

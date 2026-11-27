# Study: kernel against plain Geant4 in a large fiducial volume

!!! note
    This study was made before step 5. Two things changed since: the kernel
    now uses the cross-sections of the Geant4 tracking (the 1 % excess for four
    and five interactions seen below came from that), and the program
    `geant4_truth` became the plain Geant4 mode of the library
    ([Plain Geant4 reference and analysis](analysis.md)). The numbers below are
    kept as they were measured.

First direct comparison of the kernel with plain Geant4 (study
`studies/largefv/`, 2026-11-27). It is not yet an automated test; step 5 turns
it into one, in the geometry and selection of the paper.

## Idea

With the fiducial volume (FV) of the paper, plain Geant4 gives almost no
events. With a very large FV it gives many, so the kernel can be checked
against it directly, without any other accelerated code in between.

| | |
| --- | --- |
| Geometry | bare LXe cylinder of the paper, R = 65 cm, h = 150 cm, 3.0 g/cm³ |
| FV | R = 62 cm, h = 144 cm: 3 cm of LXe around it |
| Source | 1 MeV gammas, uniform on the cylinder surface, isotropic |
| Geant4 | 11.3.2, Livermore electromagnetic physics, 5×10⁶ primaries per run |
| Kernel | cross-sections of the same physics list (`/fastmc/gamma/xsec geant4`), accurate Compton grid, no window, `/fastmc/nscatter 1 2 3 4 5 6`, 3×10⁶ primaries |

## Event classes

The same definition on both sides: **exactly n interactions of the gamma in
the LXe, all of them inside the FV.**

- Kernel: `/fastmc/nscatter n`, weighted events.
- Geant4: program `geant4_truth` follows the primary gamma step by step and
  records every Compton scatter, photoelectric absorption and pair production:
  position and energy lost by the gamma. An event is written if none of these
  lies in the LXe outside the FV. Weight 1. Rayleigh scatters are not counted
  as interactions. Secondary particles are stopped at once, so the deposit of
  a site is the energy lost by the gamma there, as in the kernel.

Geant4 was run twice: with Rayleigh scattering switched off (the kernel has
none), and with Rayleigh scattering on.

## Result: events per primary

All deposits:

| interactions | kernel | Geant4, Rayleigh off | kernel / Geant4 | difference / error | Geant4, Rayleigh on | kernel / Geant4 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | (1.2577 ± 0.0041)×10⁻² | (1.2515 ± 0.0050)×10⁻² | 1.005 ± 0.005 | +1.0 | (1.2601 ± 0.0050)×10⁻² | 0.998 ± 0.005 |
| 2 | (3.3891 ± 0.0067)×10⁻² | (3.4039 ± 0.0083)×10⁻² | 0.996 ± 0.003 | −1.4 | (3.4055 ± 0.0083)×10⁻² | 0.995 ± 0.003 |
| 3 | (3.7069 ± 0.0060)×10⁻² | (3.7078 ± 0.0086)×10⁻² | 1.000 ± 0.003 | −0.1 | (3.6865 ± 0.0086)×10⁻² | 1.006 ± 0.003 |
| 4 | (2.5027 ± 0.0041)×10⁻² | (2.4821 ± 0.0070)×10⁻² | 1.008 ± 0.003 | +2.5 | (2.4975 ± 0.0071)×10⁻² | 1.002 ± 0.003 |
| 5 | (1.2446 ± 0.0024)×10⁻² | (1.2315 ± 0.0050)×10⁻² | 1.011 ± 0.005 | +2.4 | (1.2376 ± 0.0050)×10⁻² | 1.006 ± 0.004 |
| 6 | (4.945 ± 0.012)×10⁻³ | (4.908 ± 0.031)×10⁻³ | 1.008 ± 0.007 | +1.1 | (4.929 ± 0.031)×10⁻³ | 1.003 ± 0.007 |
| 1 to 6 | (1.2596 ± 0.0011)×10⁻¹ | (1.2568 ± 0.0016)×10⁻¹ | 1.002 ± 0.002 | +1.4 | (1.2580 ± 0.0016)×10⁻¹ | 1.001 ± 0.002 |

Summed deposit below 250 keV (the selection of the paper):

| interactions | kernel | Geant4, Rayleigh off | kernel / Geant4 | difference / error |
| --- | --- | --- | --- | --- |
| 1 | (3.682 ± 0.026)×10⁻⁴ | (3.774 ± 0.087)×10⁻⁴ | 0.975 ± 0.023 | −1.0 |
| 2 | (5.47 ± 0.09)×10⁻⁵ | (5.86 ± 0.34)×10⁻⁵ | 0.93 ± 0.06 | −1.1 |
| 3 | (6.07 ± 0.29)×10⁻⁶ | (7.8 ± 1.2)×10⁻⁶ | 0.78 ± 0.13 | −1.3 |
| 1 to 6 | (4.296 ± 0.028)×10⁻⁴ | (4.440 ± 0.094)×10⁻⁴ | 0.968 ± 0.021 | −1.5 |

Summed deposit below 50 keV, one interaction: kernel (7.11 ± 0.11)×10⁻⁵,
Geant4 (7.44 ± 0.39)×10⁻⁵, ratio 0.96 ± 0.05.

![Deposit spectra per number of interactions](img/largefv_geant4.png)

## Reading of the result

- The total rate and the rate per number of interactions agree within 1 %,
  for one to six interactions. This tests transport, forced interaction,
  process choice, several scatters and escape, against a code that shares
  only the cross-section tables.
- For four and five interactions the kernel is 0.8 to 1.1 % above Geant4
  without Rayleigh scattering, at 2.5 standard deviations each. With Rayleigh
  scattering on the difference is smaller. Too small to call with these
  statistics; step 5 measures it with more events.
- Below 250 keV and below 50 keV the kernel agrees within the errors of
  Geant4, which are 2 to 5 % here. All ratios are below 1 by one standard
  deviation. Shell binding and Doppler broadening, present in the Livermore
  model and not in the kernel, raise the rate at low deposits by a few
  percent ([study V3](physics_gamma.md)), so a ratio a little below 1 is
  expected. Step 5a adds them to the kernel.
- The deposit spectra agree over the full range. At the Compton edge
  (near 800 keV) Geant4 is smeared out and the kernel is sharp: Doppler
  broadening again.
- The gain of the kernel is visible even here: for three interactions below
  250 keV its error is four times smaller than that of Geant4, with fewer
  primaries.

## Reproduce

```
cd <some empty directory>
STUDY_N=5000000 STUDY_RAYL=inactivate <build>/studies/geant4_truth <source>/studies/largefv/geant4.mac
STUDY_N=5000000 STUDY_RAYL=activate   <build>/studies/geant4_truth <source>/studies/largefv/geant4.mac
STUDY_N=3000000 <build>/examples/detector/detector <source>/studies/largefv/kernel.mac
python <source>/studies/largefv/compare.py . 5e6 3e6 plot.png
```

The kernel file is about 4.6 GB in the temporary CSV format.

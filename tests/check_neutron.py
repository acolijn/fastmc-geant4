#!/usr/bin/env python
"""Step 7: neutrons in the kernel, light tests against plain Geant4.

Cross-sections and final states are those of the Geant4 physics list
(Shielding, high-precision neutron data); the kernel only chooses where the
interaction is and which process.

1. Attenuation. Pencil beam along a chord of 20 cm of xenon; fiducial volume =
   the LXe volume. Probability of at least one interaction: plain Geant4
   (neutron mode) against the mean of p2 of the kernel. 1 and 5 MeV.
2. Matched comparison, large fiducial volume (R = 62 cm, h = 144 cm), bare
   LXe, source on the surface. Plain Geant4 in neutron mode (sites = the
   interactions of the neutron) against the kernel without secondaries and
   without follow-out: rates for 1, 2, 3 interactions, share of the processes
   and recoil spectrum of single interactions.
3. Realistic comparison, same geometry. Plain Geant4 with real deposits,
   clustered, against the kernel with the particles of the interactions and
   the outgoing neutron followed by Geant4: rates by number of sites, and of
   events with nuclear recoils only.
4. Weights: weight = p1 p2 p3 p4 for every event; forced elastic scattering
   gives the rate of events with elastic interactions only.
5. Shielded geometry with follow-out: the run works; a part of the events is
   vetoed by the neutron coming back.

The comparison in the selection of a dark matter search, and in shielded
geometries, needs many more plain Geant4 primaries and is made on the cluster.
"""

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import fmc  # noqa: E402
import fmcrun  # noqa: E402

LARGE = ("cylinder", 62.0, 144.0, 0.0, 0.0, 0.0)
MAX_PULL = 3.5


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--n-geant4", type=int, default=400000)
    parser.add_argument("--n-kernel", type=int, default=100000)
    args = parser.parse_args()
    ok = True
    beam = str(Path(__file__).resolve().parent / "beam_chord.mac")

    def report(passed, text):
        nonlocal ok
        print(f"{'pass' if passed else 'FAIL'}  {text}")
        ok &= bool(passed)

    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        common = dict(data=args.data, particle="neutron")
        # Matched comparisons: the neutron alone (companions are on by default for neutrons).
        matched = dict(mode="kernel", neutron_secondaries=False, follow_out="none",
                       companions=False, **common)

        # 1. attenuation
        chords = {}
        for energy in (1.0, 5.0):
            setup = dict(fv=("volume", "Target"), source=beam, energy_MeV=energy)
            fmcrun.run(args.exe, directory / f"chord_g4_{energy}.h5", mode="analog-neutron",
                       n=2 * args.n_geant4, seed=81, **setup, **common)
            fmcrun.run(args.exe, directory / f"chord_k_{energy}.h5", n=200, seed=82, **setup, **matched)
            events, _, _, meta = fmc.read_tables(directory / f"chord_g4_{energy}.h5")
            kernel = fmc.read_tables(directory / f"chord_k_{energy}.h5")[0]
            chords[energy] = (len(events), meta["primaries"], float(kernel.p2.iloc[0]))

        # 2. matched
        large = dict(fv=LARGE, energy_MeV=1.0)
        fmcrun.run(args.exe, directory / "m_g4.h5", mode="analog-neutron", n=args.n_geant4, seed=83,
                   **large, **common)
        fmcrun.run(args.exe, directory / "m_k.h5", n=args.n_kernel, seed=84, nscatter=(1, 2, 3),
                   **large, **matched)
        m_g4, m_k = fmc.load(directory / "m_g4.h5"), fmc.load(directory / "m_k.h5")
        s_g4 = fmc.read_tables(directory / "m_g4.h5")[1]
        e_k, s_k = fmc.read_tables(directory / "m_k.h5")[:2]

        # 3. realistic
        fmcrun.run(args.exe, directory / "r_g4.h5", mode="analog-deposits", n=args.n_geant4, seed=85,
                   **large, **common)
        fmcrun.run(args.exe, directory / "r_k.h5", mode="kernel", n=args.n_kernel, seed=86,
                   nscatter=(1, 2, 3, 4, 5, 6), **large, **common)
        r_g4, r_k = fmc.load(directory / "r_g4.h5"), fmc.load(directory / "r_k.h5")

        # 4. forced elastic
        fmcrun.run(args.exe, directory / "el.h5", n=args.n_kernel, seed=87, nscatter=(1, 2),
                   neutron_force_elastic=True, **large, **matched)
        elastic = fmc.load(directory / "el.h5")

        # 5. shielded, follow-out on and off
        shielded = dict(preset="presets/shielded.mac", source="presets/shielded_source.mac",
                        fv=("cylinder", 60.0, 140.0, 0.0, 0.0, 0.0), energy_MeV=2.0,
                        n=max(2000, args.n_kernel // 20), nscatter=(1,), mode="kernel",
                        companions=False, **common)
        fmcrun.run(args.exe, directory / "s_on.h5", seed=88, **shielded)
        fmcrun.run(args.exe, directory / "s_off.h5", seed=88, follow_out="none", **shielded)
        s_on, s_off = fmc.load(directory / "s_on.h5"), fmc.load(directory / "s_off.h5")

    # 1.
    print("Attenuation on a chord of 20 cm of xenon (effective optical depth):")
    for energy, (interacted, n, p2) in chords.items():
        survival = 1.0 - interacted / n
        tau, error = -math.log(survival), math.sqrt((1.0 - survival) / (survival * n))
        tau_kernel = -math.log(1.0 - p2)
        pull = (tau_kernel - tau) / error
        report(abs(pull) < MAX_PULL,
               f"{energy:g} MeV: plain Geant4 {tau:.4f} ± {error:.4f}, kernel {tau_kernel:.4f} "
               f"(difference {100 * (tau_kernel / tau - 1):+.2f} %, {pull:+.2f} errors)")

    # 2.
    def table(geant4, kernel, selections, title):
        print(f"\n### {title}\n")
        print("| selection | plain Geant4 | kernel | ratio | difference / error |")
        print("| --- | --- | --- | --- | --- |")
        pulls = []
        for label, select in selections:
            g, a = fmc.score(geant4, select(geant4)), fmc.score(kernel, select(kernel))
            if g["rate"] <= 0 or a["rate"] <= 0:
                print(f"| {label} | {g['rate']:.3e} | {a['rate']:.3e} | | |")
                continue
            ratio = a["rate"] / g["rate"]
            error = ratio * np.hypot(a["error"] / a["rate"], g["error"] / g["rate"])
            pulls.append(fmc.compare(a, g))
            print(f"| {label} | {g['rate']:.4e} ± {g['error']:.1e} | {a['rate']:.4e} ± {a['error']:.1e} | "
                  f"{ratio:.3f} ± {error:.3f} | {pulls[-1]:+.2f} |")
        return np.array(pulls)

    pulls = table(m_g4, m_k,
                  [(f"{k} interaction{'s' if k > 1 else ''}", lambda run, k=k: run.select(nsites=k))
                   for k in (1, 2, 3)]
                  + [("1 interaction, recoil 5 to 15 keV",
                      lambda run: run.select(nsites=1, edep=(5.0, 15.0))),
                     ("1 interaction, recoil above 15 keV",
                      lambda run: run.select(nsites=1, edep=(15.0, 1e9))),
                     ("1 interaction, recoil below 5 keV",
                      lambda run: run.select(nsites=1, edep=(0.0, 5.0)))],
                  "Matched: 1 MeV neutrons, large fiducial volume, interactions of the neutron")
    report(len(pulls) == 6 and np.abs(pulls).max() < MAX_PULL and np.sqrt((pulls**2).mean()) < 2.0,
           f"matched comparison: root mean square of difference / error "
           f"{float(np.sqrt((pulls**2).mean())):.2f}")
    # Process of the single interaction: shares, plain Geant4 against kernel.
    single_g4 = s_g4.groupby("event").filter(lambda g: len(g) == 1)
    share_g4 = single_g4.groupby("process").size() / len(single_g4)
    single_k = s_k.merge(e_k[e_k.nscatter == 1][["event", "weight"]], on="event")
    share_k = single_k.groupby("process").weight.sum() / single_k.weight.sum()
    print("\nprocess of the single interaction, plain Geant4:",
          {k: round(float(v), 4) for k, v in share_g4.items()})
    print("process of the single interaction, kernel:      ",
          {k: round(float(v), 4) for k, v in share_k.items()})
    elastic_g4, elastic_k = float(share_g4.get("hadElastic", 0)), float(share_k.get("hadElastic", 0))
    error = math.sqrt(elastic_g4 * (1 - elastic_g4) / len(single_g4)) * 1.5
    report(abs(elastic_k - elastic_g4) < MAX_PULL * error + 0.005,
           f"elastic share of single interactions: plain Geant4 {elastic_g4:.4f}, kernel {elastic_k:.4f}")

    # 3.
    pulls = table(r_g4, r_k,
                  [(f"{k} site{'s' if k > 1 else ''}", lambda run, k=k: run.select(nsites=k))
                   for k in (1, 2, 3)]
                  + [("1 site, nuclear recoil only",
                      lambda run: run.select(nsites=1, extra=run.events.nsites_er.values == 0)),
                     ("any number of sites, with electronic energy",
                      lambda run: run.select(nsites=[1, 2, 3], extra=run.events.nsites_er.values > 0))],
                  "Realistic: real deposits clustered; kernel with secondaries and outgoing "
                  "neutron followed by Geant4")
    report(len(pulls) == 5 and np.abs(pulls).max() < MAX_PULL and np.sqrt((pulls**2).mean()) < 2.0,
           f"realistic comparison: root mean square of difference / error "
           f"{float(np.sqrt((pulls**2).mean())):.2f}")

    # 4.
    product = e_k.p1 * e_k.p2 * e_k.p3 * e_k.p4
    report(float(np.abs(e_k.weight / product - 1.0).max()) < 1e-9 and float(e_k.p3.min()) == 1.0,
           "weights: weight = p1 p2 p3 p4, p3 = 1 without forced elastic scattering")
    only_elastic = s_k.groupby("event").process.agg(lambda p: (p == "hadElastic").all())
    reference = m_k.events.merge(only_elastic.rename("elastic"), left_on="index", right_index=True)
    for k in (1, 2):
        a = fmc.score(elastic, elastic.select(nsites=k))
        mask = m_k.select(nsites=k) & reference.elastic.values
        b = fmc.score(m_k, mask)
        pull = fmc.compare(a, b)
        report(abs(pull) < MAX_PULL and float(elastic.events.p3.max()) < 1.0,
               f"forced elastic, {k} interaction{'s' if k > 1 else ''}: {a['rate']:.4e} ± {a['error']:.1e}; "
               f"elastic-only events of the free choice {b['rate']:.4e} ± {b['error']:.1e} ({pull:+.2f})")

    # 5.
    on, off = fmc.score(s_on), fmc.score(s_off)
    report(on["rate"] > 0 and on["rate"] < off["rate"] and len(s_on.events) > 20,
           f"shielded, 2 MeV neutrons from the steel, 1 interaction: straight escape "
           f"{off['rate']:.3e} ± {off['error']:.1e}, outgoing neutron followed "
           f"{on['rate']:.3e} ± {on['error']:.1e} (ratio {on['rate'] / off['rate']:.2f})")

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

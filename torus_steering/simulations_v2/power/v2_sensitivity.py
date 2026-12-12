"""v2: how the node-power comparison depends on the two numbers v1 got wrong.

  * OCS ports per node (6 / 12 / 24) at Palomar's 0.79 W per port
  * optical link electronics (0.5 / 1 / 2 / 3 pJ/b: driver, TIA, CDR/retiming, SerDes interface)
Node power is linear in both, so it is recomputed from results/rs_main.csv (main comb case):
  node = router + E_opt * bits + heater + rings + laser + ports * P_port      (optical designs)
  node = router + 5.3 pJ/b * bits                                              (E)
Output: results/v2_sensitivity.csv
"""
import csv
import os

import power_steering as ps
import rate_steering as rs

PORTS = (6, 12, 24)
E_OPT = (0.5, 1.0, 2.0, 3.0)


def run():
    rows = [r for r in csv.DictReader(open(os.path.join(rs.RES, "rs_main.csv"))) if r["comb_case"] == rs.MAIN]
    out = []
    for r in rows:
        d, w = r["design"], r["workload"]
        if r["node_W"] in ("", "nan"):
            continue
        node = float(r["node_W"])
        bits = sum(2 * float(x) for x in r["bandwidth_xyz_Gbps"].split("/"))
        has_ocs = d in ("O-A", "O-B", "P1")
        if d == "E":
            base = node
        else:
            base = node - ps.E_TXRX_OPT_FJ * bits / 1e6 - (ps.P_OCS_PORT * rs.F_FIBERS if has_ocs else 0.0)
        for ports in PORTS:
            for e in E_OPT:
                v = base if d == "E" else base + 1000 * e * bits / 1e6 + (ps.P_OCS_PORT * ports if has_ocs else 0.0)
                out.append(dict(workload=w, design=d, ocs_ports=ports, e_opt_pJ=e, node_W=round(v, 3),
                                energy_J_per_iter=round(v * 64 * float(r["time_us"]) * 1e-6 / rs.ITERS[w], 5)))
    with open(os.path.join(rs.RES, "v2_sensitivity.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(out[0]))
        wr.writeheader()
        wr.writerows(out)
    print(f"written results/v2_sensitivity.csv ({len(out)} rows)")


if __name__ == "__main__":
    run()

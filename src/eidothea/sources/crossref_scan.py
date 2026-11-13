"""Search the public Crossref API for journal articles on the mechanical, magnet and drive-electronics side of a humanoid.

    eidothea crossref-scan --out data/papers/journal_scan_2026-10/crossref_hits.tsv

Why Crossref: IEEE Xplore blocks automated clients and Scopus needs a licence key, while Crossref indexes the same IEEE, Elsevier,
ASME and Wiley journals (T-Mechatronics, T-IE, T-Magnetics, T-Energy Conversion, Mechanism and Machine Theory, Tribology, ...)
with DOIs and citation counts and needs no key. It does NOT carry abstracts for most of those publishers, so what comes
out is title, venue, year and citations only: a reading list ranked by relevance and citations, not evidence. Open the DOI.
Results are filtered to journals with a mechanical, electrical-machine or robotics name and to titles that share two words
with the query, then ranked by citations.
"""

import re
import time
import urllib.parse
import urllib.request
import json
Q = {
 "roller_screw": ["planetary roller screw load distribution efficiency", "planetary roller screw electromechanical actuator", "roller screw linear actuator legged robot humanoid", "ball screw actuator humanoid knee"],
 "strain_wave": ["strain wave gear flexspline fatigue", "harmonic drive torsional stiffness hysteresis kinematic error", "harmonic drive efficiency friction model robot joint", "strain wave gear tooth profile design"],
 "cycloidal": ["cycloidal drive efficiency stiffness robot joint", "cycloidal reducer backlash transmission error"],
 "qdd": ["quasi-direct drive actuator legged robot", "proprioceptive actuator torque density design", "backdrivable high ratio gearbox robot actuator", "actuator design humanoid robot joint high torque density"],
 "planetary": ["planetary gear efficiency backdrivability robot actuator", "Wolfrom planetary gear train design efficiency", "compound planetary gear high reduction ratio robot"],
 "variable_ratio": ["variable transmission ratio mechanism knee actuator", "nonlinear transmission legged robot actuator torque matching", "motor transmission selection optimal gear ratio robot"],
 "sea": ["series elastic actuator design torque density", "variable stiffness actuator review", "parallel elastic actuator energy efficiency legged robot", "clutchable elastic actuator energy storage"],
 "motor_design": ["permanent magnet synchronous motor design robot joint torque density", "frameless torque motor robot actuator optimization", "outer rotor permanent magnet motor low speed high torque", "axial flux permanent magnet machine torque density", "fractional slot concentrated winding permanent magnet machine"],
 "winding_thermal": ["hairpin winding slot fill factor machine", "thermal analysis lumped parameter permanent magnet synchronous motor", "motor cooling liquid oil spray stator winding", "thermal management electric actuator robot overload", "short-time overload torque motor thermal model robot"],
 "magnet_material": ["NdFeB grain boundary diffusion dysprosium-free coercivity", "permanent magnet demagnetization high temperature motor", "magnet segmentation eddy current loss rotor", "thin lamination iron loss high frequency motor", "cobalt iron laminations high saturation electrical machine", "soft magnetic composite electrical machine", "amorphous nanocrystalline core high speed motor"],
 "ripple": ["cogging torque reduction skew permanent magnet machine", "torque ripple reduction high pole count machine"],
 "mag_gear": ["magnetic gear torque density", "pseudo direct drive magnetic gear motor", "magnetically geared machine robot"],
 "drive": ["SiC GaN inverter high power density motor drive", "field oriented control high electrical frequency delay compensation", "integrated motor drive power density robot joint"],
 "gear_material": ["gear tooth bending fatigue case hardened steel", "additive manufacturing gears metal fatigue", "polymer gears robot actuators wear", "gear shock load impact tooth strength"],
 "bearing_lube": ["thin section crossed roller bearing robot joint", "grease lubrication harmonic drive life", "actuator reliability lifetime robot joint failure"],
 "sensing": ["joint torque sensor design strain gauge robot", "magnetic encoder absolute joint dual encoder robot", "sensorless torque estimation motor current robot joint"],
 "hydraulic": ["electro-hydrostatic actuator humanoid", "hydraulic actuator legged robot power density"],
 "brake": ["electromagnetic brake robot joint power-off", "torque limiter overload protection robot joint", "impact tolerant actuator legged robot fall"],
 "tendon": ["tendon driven actuator capstan humanoid hand forearm", "cable transmission low backlash robot joint"],
 "bio": ["musculoskeletal humanoid actuator muscle tendon", "artificial muscle review power density", "biarticular actuator legged robot"],
}
def get(q):
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
        "query.bibliographic": q, "rows": 25, "filter": "type:journal-article,from-pub-date:2012-01-01",
        "select": "DOI,title,container-title,issued,is-referenced-by-count,author,abstract,publisher"})
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "actuator-lit-scan/1.0"}), timeout=40) as r:
                return json.load(r)["message"]["items"]
        except Exception:
            time.sleep(2 * (a + 1))
    return []

GOOD = re.compile(r"mechatronic|industrial electronics|magnetics|energy conversion|robotics|mechanism and machine|mechanical design|power electronics|"
                  r"industry applications|automation science|access|machine|actuator|sensors|tribology|wear|gear|bearing|mechanics|machines|actuators", re.I)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-topic", type=int, default=12)
    args = ap.parse_args()
    rows = []
    for topic, qs in Q.items():
        seen = {}
        for q in qs:
            for it in get(q):
                year = (it.get("issued", {}).get("date-parts") or [[None]])[0][0]
                title = (it.get("title") or [""])[0]
                venue = (it.get("container-title") or [""])[0]
                qw, tw = set(re.findall(r"[a-z]{4,}", q.lower())), set(re.findall(r"[a-z]{4,}", title.lower()))
                if it.get("DOI") in seen or not year or year < 2013 or len(qw & tw) < 2 or not GOOD.search(venue):
                    continue
                seen[it["DOI"]] = (topic, year, venue, it.get("is-referenced-by-count", 0), it["DOI"], title)
            time.sleep(0.3)
        rows += sorted(seen.values(), key=lambda r: -r[3])[:args.per_topic]
    with open(args.out, "w") as f:
        f.write("topic\tyear\tvenue\tcitations\tdoi\ttitle\n")
        for r in rows:
            f.write("\t".join(str(x).replace("\t", " ") for x in r) + "\n")
    print(f"{len(rows)} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

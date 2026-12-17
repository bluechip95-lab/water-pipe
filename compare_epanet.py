# -*- coding: utf-8 -*-
"""
compare_epanet.py : 시연 프로그램에서 내보낸 epanet_input.json 을 EPANET(WNTR)으로 돌려
epanet_result.json 을 만든다. 이 파일을 시연 프로그램 ⑤탭의 [EPANET 결과 불러오기]로 읽으면 비교표가 나온다.

사용:  python compare_epanet.py epanet_input.json
필요:  pip install wntr numpy
"""
import json, re, sys
import numpy as np
import wntr

FREE = ["J1", "JA1", "JA2", "JB1", "JBM", "JB2", "JD1", "JD2", "JD3"]
LINKS = ["A1", "A2", "A3", "B1", "B2A", "B2B", "B3", "C", "BR", "OA", "O1", "BM", "OC"]
NSTEP = 288
LIMITS = {"T1": [1, 8], "TA": [1, 7], "TM": [1, 8]}


def strip_pda(txt):
    # WNTR 로 읽을 때 문제 될 수 있는 옵션 줄은 빼고, 아래에서 직접 설정한다
    pat = re.compile(r"\s*(Demand Model|Minimum Pressure|Required Pressure|Pressure Exponent)\b", re.I)
    return "\n".join(l for l in txt.splitlines() if not pat.match(l))


def run(inp_text, tag):
    path = tag + ".inp"
    open(path, "w", encoding="utf-8").write(strip_pda(inp_text))
    wn = wntr.network.WaterNetworkModel(path)
    h = wn.options.hydraulic
    h.demand_model = "PDD"
    h.minimum_pressure = 0.0
    h.required_pressure = 15.0
    h.pressure_exponent = 0.5
    t = wn.options.time
    t.duration = 48 * 3600
    t.hydraulic_timestep = 600
    t.pattern_timestep = 600
    t.report_timestep = 600
    t.report_start = 0
    res = wntr.sim.EpanetSimulator(wn).run_sim()
    idx = [k * 600 for k in range(NSTEP)]
    flow = res.link["flowrate"].loc[idx] * 3600.0
    pres = res.node["pressure"].loc[idx]
    dem = res.node["demand"].loc[idx] * 3600.0
    out = {"lvl": [float(x) for x in pres["T1"].values], "lvlA": [float(x) for x in pres["TA"].values], "lvlM": [float(x) for x in pres["TM"].values], "sup": [float(x) for x in (dem["JD1"] + dem["JD2"] + dem["JD3"]).values],
           "q": {}, "p": {}}
    for k in LINKS:
        out["q"][k] = [float(x) for x in flow[k].values]
    out["q"]["PS"] = [float(x) for x in sum(flow["P%d" % i] for i in range(1, 5)).values]
    for n in FREE:
        out["p"][n] = [float(x) for x in pres[n].values]
    return out


def summarize(mine, ep, name):
    def near(l, lo, hi):
        l = np.array(l)
        return (l > hi - 0.03) | (l < lo + 0.03)
    lb = np.array(mine["lvl"]); la = np.array(mine["lvlA"]); lm = np.array(mine["lvlM"])
    # 배수지 수위(바닥 기준 m)가 HWL/LWL 근처인 시각은 제외 (한계 도달 시 EPANET과 처리 방식이 달라짐)
    lim = LIMITS
    mask = ~(near(lb, *lim["T1"]) | near(ep["lvl"], *lim["T1"]) | near(la, *lim["TA"]) | near(ep["lvlA"], *lim["TA"]) | near(lm, *lim["TM"]) | near(ep["lvlM"], *lim["TM"]))
    print("\n[%s] 비교한 시각 %d/%d (배수지 HWL·LWL 도달 구간 제외)" % (name, mask.sum(), NSTEP))

    def line(label, a, b, tol, unit):
        d = np.abs(np.array(a) - np.array(b))[mask]
        m = float(d.max()) if d.size else float("nan")
        print("  %-14s 최대 차이 %9.3f %-8s (허용 %.3f) %s" % (label, m, unit, tol, "일치" if m <= tol else "차이 큼"))

    line("B배수지 수위", mine["lvl"], ep["lvl"], 0.20, "m")
    line("C배수지 수위", mine["lvlM"], ep["lvlM"], 0.20, "m")
    line("A배수지 수위", mine["lvlA"], ep["lvlA"], 0.20, "m")
    for k in ["PS"] + LINKS:
        peak = max(abs(x) for x in mine["q"][k])
        line(k + " 유량", mine["q"][k], ep["q"][k], max(0.03 * peak, 5), "m3/h")
    for n in FREE:
        line(n + " 압력", [x / 10 for x in mine["p"][n]], [x / 10 for x in ep["p"][n]], 0.20, "kg/cm2")


def main():
    if len(sys.argv) < 2:
        print("사용법: python compare_epanet.py epanet_input.json")
        sys.exit(1)
    b = json.load(open(sys.argv[1], encoding="utf-8"))
    global LIMITS
    LIMITS = b["limits"]
    out = {"hash": b["hash"], "base": run(b["inp_base"], "정상"), "iso": run(b["inp_iso"], "사고_" + b["iso"])}
    json.dump(out, open("epanet_result.json", "w"))
    summarize(b["mine"]["base"], out["base"], "정상 운영")
    summarize(b["mine"]["iso"], out["iso"], "사고 구간 격리 (%s)" % b["iso"])
    print("\n저장: epanet_result.json  → 시연 프로그램 ⑤탭에서 [EPANET 결과 불러오기]")


if __name__ == "__main__":
    main()

# n, name, yahoo ticker, source ticker(s), primary, secondary, sleeve
L = """1|Lumentum|LITE|LITE.O|Optics|Lasers|opt
2|Marvell|MRVL|MRVL.O|Connectivity|ASIC design service|opt
3|Ciena|CIEN|CIEN.N|Optics|Long-haul|opt
4|Semtech|SMTC|SMTC.O|Connectivity|Analog|opt
5|Macom|MTSI|MTSI.O|Connectivity|Analog|opt
6|Coherent|COHR|COHR.N|Optics||opt
7|Yuanjie|688498.SS|688498.SS|Optics|Lasers|opt
8|Suzhou Dongshan (Source Photonics)|002384.SZ|002384.SZ|Optics|Lasers|opt
9|AAOI|AAOI|AAOI.O|Optics||opt
10|ams OSRAM|AMS.SW|AMS.SW|Micro-emitters||opt
11|SiTime|SITM|SITM.O|Timing||opt
12|Frequency Electronics|FEIM|FEIM.O|Timing||opt
13|Aeva|AEVA|AEVA.O|SOA|LiDAR|opt
14|Nokia|NOK|NOK.N, NOKIA.HE|Connectivity|Long-haul|opt
15|Vital Materials / Photonics||Private|InP wafers||opt
16|Yunnan Germanium|002428.SZ|002428.SZ|InP wafers||opt
17|AXTI|AXTI|AXTI.O|InP wafers||opt
18|soitec|SOI.PA|SOI.PA|SOI wafers||opt
19|Astera Labs|ALAB|ALAB.O|Connectivity|Re-timers|opt
20|Credo|CRDO|CRDO.O|Connectivity|Re-timers|opt
21|Montage|688008.SS|688008.SS|Connectivity|Re-timers|opt
22|Parade|4966.TWO|4966.TW|Connectivity|Re-timers|opt
23|TTMI|TTMI|TTMI.O|PCB||opt
24|Tower Semi|TSEM|TSEM.O, TSEM.TA|Fab||fab
25|UMC|UMC|UMC.N, 2303.TW|Fab||fab
26|Global Foundries|GFS|GFS.O|Fab||fab
27|Shunsin|6451.TW|6451.TW|Optics|Assembly|asm
28|Fabrinet|FN|FN.N|Optics||asm
29|TFC|300394.SZ|300394.SZ|Optics|Assembly|asm
30|Eurofins Scientific|ERF.PA|ERF.PA|Analysis services||asm
31|Msscorps|6830.TW|6830.TW|Analysis services||asm
32|Xintec|3374.TWO|3374.TW|Packaging/testing||asm
33|FOCI|3363.TWO|3363.TW|CPO packaging|Specialty passives|asm
34|Flex|FLEX|FLEX.O|JDM design services||asm
35|Keysight|KEYS|KEYS.N|Test equipment|Electrical|tst
36|Viavi|VIAV|VIAV.O|Test equipment|Optical|tst
37|Santec|6777.T|6777.T|Test equipment|Optical|tst
38|Besi|BESI.AS|BESI.AS|Semicap|Hybrid bonding|tst
39|Aixtron|AIXA.DE|AIXA.DE|Semicap|Epi|tst
40|Teradyne|TER|TER.O|Semicap|ATE|tst
41|Advantest|6857.T|6857.T|Semicap|ATE|tst
42|Formfactor|FORM|FORM.O|Semicap|ATE|tst
43|Technoprobe|TPRO.MI|TPRO.BIT|Probe cards||tst
44|MPI|6223.TWO|6223.TW|Probe cards||tst
45|Aehr|AEHR|AEHR.O|Semicap|Burn-in|tst
46|AEM Singapore|AWX.SI|AWX.SI|Semicap|Burn-in|tst
47|Hon Precision|7769.TW|7769.TW|Semicap|Diversified test|tst
48|Rigaku|268A.T|268A.T|Semicap|X-ray|tst
49|RoboTechnik (owns Ficontec)|300757.SZ|300757.SZ|Semicap|Optical active alignment|tst
50|Asta Energy|1AST.VI|1AST.VI|Copper wires||pwr
51|Delta Electronics|2308.TW|2308.TW|Diversified power electronics (finished devices)||pwr
52|STM|STM|STM.N, STMPA.PA|Power IC (Si, SiC)|Diversified analog, growing SiPho|pwr
53|Infineon|IFX.DE|IFX.DE|Diversified power electronics (SiC, Si, GaN)||pwr
54|Navitas|NVTS|NVTS.O|GaN power IC||pwr
55|Vicor|VICR|VICR.O|Specialty vertical power ICs||pwr
56|Wolfspeed|WOLF|WOLF.N|SiC||pwr
57|Musashi|7220.T|7220.T|Supercapacitors||pwr
58|Bloom Energy|BE|BE.N|Fuel cells||pwr
59|Enchanted Rock|EROC|EROC.N|Specialty nat gas turbines||pwr
60|Cerebras|CBRS|CBRS.O|Neocloud|Wafer-scale compute|cmp
61|Mediatek|2454.TW|2454.TW|ASIC design services|Smartphone|cmp
62|Qualcomm|QCOM|QCOM.O|Smartphone||cmp
63|Altera||IPO "Soon"|FPGA|Cyber|cmp
64|Rambus|RMBS|RMBS.O|MRDIMM|Cyber?|cmp
65|Arm|ARM|ARM.O|CPU|OpenAI/SoftBank proxy|cmp
66|Lattice|LSCC|LSCC.O|FPGA|Cyber|cmp
67|Carbios SAS|ALCRB.PA|ALCRB.PA|Biotech|Recycling|oth
68|Moderna|MRNA|MRNA.O|Biotech|Cancer vaccine|oth
69|American Tower|AMT|AMT.N|REIT|Wireless|oth
70|Crown Castle|CCI|CCI.N|REIT|Wireless|oth
71|F5|FFIV|FFIV.O|Cyber||oth
72|BHP|BHP|BHP.N|Mining/materials||oth
73|Southern Copper|SCCO|SCCO.N|Mining/materials||oth
74|Ericsson|ERIC|ERIC.O|Wireless equipment||oth
75|Verizon|VZ|VZ.N|Telco||oth
76|Howmet Aerospace|HWM|HWM.N|Aerospace|Specialty metal parts|oth"""
ROWS = [dict(zip(("n", "name", "y", "src", "p", "s", "g"), x.split("|"))) for x in L.split("\n")]
if __name__ == "__main__":
    from collections import Counter
    print(len(ROWS), sum(1 for r in ROWS if r["y"]), Counter(r["g"] for r in ROWS))

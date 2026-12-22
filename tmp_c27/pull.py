import time,yfinance as yf,pandas as pd
T="""CHRW BT-A.L CAP.PA ENS ENR.DE GEV RIG VAL NE SDRL HP NBR ALB SQM ELV.AX PLS.AX 1772.HK 9696.HK BHP.AX FCX SCCO ANTO.L RIO.AX ODFL JBHT KNX TFII XPO
6981.T SGM.AX ASX AMKR KLIC BESI.AS AMAT INTC 4004.T 300476.SZ 007660.KS 3205.TWO CLS TTMI 8021.TW HII GD TKMS.DE
YETI FOXF ASO DOO PLAY LYV FUN RICK SGI SNBR WHR POOL LOW TTC LAD ALGN EYE WRBY OMF CACC SYF COF OPFI DAVE XYZ UPBD OPBK WSBF KRNY OPY TREE MAX QNST EVER NRDS
CHH ABNB DAL UAL EVLV DKS ADS.DE 6768.TW BOOT RBI.VI DQ 3750.HK 1211.HK XPEV ZTO 6936.HK 0816.HK 6049.HK 2156.HK LKNCY ATAT HTHT ACMR IBE.MC ENEL.MI ENGI.PA EOAN.DE RWE.DE SSE.L PGE.WA FORTUM.HE
CA1.DE 0175.HK MGA JMIA SNPS BA AIR.PA WPP.L BTC-USD STRD RDW MRCY AVIO.MI MDA.TO HXL TXT LDOS LHX NOC VOYG SPY""".split()
C={}
for t in dict.fromkeys(T):
    h=[]
    for a in range(3):
        try:
            h=yf.Ticker(t).history(start="2025-10-15",auto_adjust=True)
            if len(h): break
        except Exception as e: print(t,e)
        time.sleep(2)
    if not len(h): print("NO PRICE",t); continue
    h.index=pd.to_datetime([d.strftime("%Y-%m-%d") for d in h.index]); C[t]=h.Close[~h.index.duplicated()]
pd.DataFrame(C).round(4).to_csv("tmp_c27/close26.csv"); print("got",len(C))

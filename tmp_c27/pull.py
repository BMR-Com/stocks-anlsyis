import json,time,yfinance as yf,pandas as pd,numpy as np
T="""U RBLX APP ZETA 1810.HK HPQ ZBRA SONO 7974.T 7751.T 2353.TW 6809.HK RMBS 3044.TW 222800.KQ 353200.KS 356860.KQ 007810.KS NOD.OL DGII 6723.T 2379.TW AMBA 6166.TW 6579.TW IOT.MI
3081.TWO 042700.KS 6976.T 8299.TWO SIVE.ST 2577.HK AAOI OSPN MITK YOU WAY SMID CECO SPXC FRMI SHAZ BCE.TO OVH.PA PROX.BR CAP.PA IDR.MC QQ.L IOS.DE ORA.PA TELIA.ST 3778.T 9432.T MAQ.AX
G24.DE HEM.ST REA.AX AUTO.L CARG JBS TSN TXRH MAA CPT NXRT VMC CRSP BEAM STMN.SW ALGN NVST HSIC AMRX CAST.ST 7711.T 6378.T 1945.T 604A.T 052690.KS 046120.KQ 105840.KS 126720.KS 051600.KS 7013.T 5631.T
VSNT SBGI NXST SSP GTN MANU MTCH GRND ELF PUIG.MC MTZ DTM ORA STEW YEXT SMWB SPY""".split()
O={}
for t in T:
    k=yf.Ticker(t); d={}
    try:
        h=k.history(period="10y",auto_adjust=True).Close.dropna(); h.index=pd.to_datetime([x.strftime("%Y-%m-%d") for x in h.index])
        d["first"]=str(h.index[0])[:10]; e=h.index[-1]
        for y in (3,5,10):
            b=h[:e-pd.DateOffset(years=y)]
            d[f"tsr{y}"]=float(h.iloc[-1]/b.iloc[-1]-1) if len(b) else None
        d["m"]={str(a)[:7]:round(float(v),4) for a,v in h.resample("ME").last().items()}
    except Exception as x: print(t,"h",x)
    if t!="SPY":
        try:
            i=k.info; d["summary"]=i.get("longBusinessSummary"); d["emp"]=i.get("fullTimeEmployees")
            d["off"]=[{a:o.get(a) for a in("name","title","age","totalPay")} for o in (i.get("companyOfficers") or [])[:8]]
            d["country"]=i.get("country"); d["insid"]=i.get("heldPercentInsiders")
        except Exception as x: print(t,"i",x)
        try:
            a=k.income_stmt
            for n,l in (("rev","Total Revenue"),("ni","Net Income"),("oi","Operating Income"),("gp","Gross Profit"),("sh","Diluted Average Shares"),("rd","Research And Development")):
                if l in a.index: d[n]={str(c)[:4]:float(v) for c,v in a.loc[l].dropna().items()}
        except Exception as x: print(t,"is",x)
        try:
            c=k.cashflow
            for n,l in (("fcf","Free Cash Flow"),("sbc","Stock Based Compensation"),("bb","Repurchase Of Capital Stock"),("iss","Issuance Of Capital Stock")):
                if l in c.index: d[n]={str(q)[:4]:float(v) for q,v in c.loc[l].dropna().items()}
        except Exception as x: print(t,"cf",x)
        try:
            z=k.get_earnings_dates(limit=20); z=z.dropna(subset=["Reported EPS","EPS Estimate"])
            d["beats"]=[int((z["Reported EPS"]>z["EPS Estimate"]).sum()),int(len(z))]
        except Exception as x: print(t,"ed",str(x)[:80])
        try:
            p=k.insider_purchases; d["insp"]=p.to_dict("records")
        except Exception as x: pass
    O[t]=d; time.sleep(.4)
json.dump(O,open("tmp_c27/mgmt.json","w"),default=str); print("done",len(O))

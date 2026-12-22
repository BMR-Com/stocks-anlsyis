import json,time,yfinance as yf,pandas as pd
T="""U RBLX APP ZETA 1810.HK HPQ ZBRA SONO 7974.T 7751.T 2353.TW 688008.SS 6809.HK RMBS 3044.TW 222800.KQ 353200.KS 356860.KQ 007810.KS NOD.OL DGII 6723.T 2379.TW AMBA 6166.TW 6579.TW IOT.MI
3081.TWO 042700.KS 6976.T 8299.TWO SIVE.ST 2577.HK AAOI OSPN MITK YOU WAY SMID CECO SPXC FRMI SHAZ BCE BCE.TO OVH.PA PROX.BR CAP.PA IDR.MC QQ.L IOS.DE ORA.PA TELIA.ST 3778.T 9432.T PRESIGHT.AE MAQ.AX
G24.DE HEM.ST REA.AX AUTO.L CARG JBS TSN MBRF3.SA TXRH MAA CPT NXRT VMC CRSP BEAM STMN.SW ALGN NVST HSIC AMRX CAST.ST 7711.T 6378.T 1945.T 604A.T 052690.KS 046120.KQ 105840.KS 126720.KS 051600.KS 7013.T 5631.T
VSNT SBGI NXST SSP GTN MANU MTCH GRND ELF PUIG.MC MTZ DTM ORA STEW BRK-B JPM EPD CSCO TRV EVR YEXT SMWB
ACN IBM ZM TGT UPS INTU DG GIB AVY BAH CTSH 2454.TW QCOM ADI AAPL 0992.HK DELL CRSR MOH CNC OSCR OMC WPP WVE ARWR ALNY MC.PA KER.PA RL CFR.SW AS 1913.HK CMG CAVA SG 6954.T CPG.L
SPY RSP QQQ IWM ^GSPC ^STOXX ^N225 ^KS11 ^TWII EURUSD=X""".split()
T=list(dict.fromkeys(T)); C={};V={};H={};L={};info={}
K="shortName longName currency financialCurrency marketCap enterpriseValue beta forwardPE trailingPE priceToSalesTrailing12Months enterpriseToEbitda enterpriseToRevenue priceToBook trailingEps forwardEps revenueGrowth earningsGrowth grossMargins operatingMargins ebitdaMargins profitMargins returnOnEquity freeCashflow operatingCashflow totalRevenue ebitda totalCash totalDebt debtToEquity targetMeanPrice targetMedianPrice targetHighPrice targetLowPrice numberOfAnalystOpinions recommendationKey recommendationMean shortPercentOfFloat shortRatio heldPercentInsiders heldPercentInstitutions dividendYield sector industry currentPrice sharesOutstanding floatShares mostRecentQuarter payoutRatio averageVolume".split()
for t in T:
    tk=yf.Ticker(t)
    for a in range(3):
        try:
            h=tk.history(period="3y",auto_adjust=True)
            if len(h): break
        except Exception as e: print(t,e)
        time.sleep(2)
    if not len(h): print("NO PRICE",t); continue
    h.index=pd.to_datetime([d.strftime("%Y-%m-%d") for d in h.index]); h=h[~h.index.duplicated()]
    C[t]=h.Close;V[t]=h.Volume;H[t]=h.High;L[t]=h.Low
    if t.startswith("^") or "=" in t: continue
    d={}
    try: d={k:tk.info.get(k) for k in K}
    except Exception as e: print("INFO",t,e)
    for n in ("earnings_estimate","revenue_estimate","eps_trend","eps_revisions"):
        try: d[n]=json.loads(getattr(tk,n).to_json(orient="index"))
        except Exception: pass
    try: d["cal"]=str((tk.calendar or {}).get("Earnings Date"))
    except Exception: pass
    try:
        q=tk.quarterly_income_stmt.loc["Total Revenue"].dropna(); d["qrev"]={str(k)[:10]:float(v) for k,v in q.items()}
    except Exception: pass
    info[t]=d; time.sleep(.3)
for n,x in (("close",C),("vol",V),("high",H),("low",L)): pd.DataFrame(x).round(4).to_csv(f"tmp_c27/{n}.csv")
json.dump(info,open("tmp_c27/info.json","w")); print(len(C),len(info))

import streamlit as st
import streamlit.components.v1 as components
import ccxt
import pandas as pd
import feedparser
from google import genai
from datetime import datetime, timedelta
import pytz
import re
import time

st.set_page_config(page_title="Ultra Radar Sniper M5", page_icon="⏱️", layout="wide")
st.title("⏱️ Ultra Radar Sniper M5 — Sincronizado")

relogio_html = """
<div style="background:#0e1117;border:1px solid #262730;border-radius:12px;padding:14px;display:flex;justify-content:space-around;align-items:center;font-family:monospace;color:#fff;margin-bottom:10px;">
  <div style="text-align:center;">
    <div style="font-size:11px;color:#9ca3af;">HORARIO OFICIAL (BRASILIA)</div>
    <div id="rel" style="font-size:26px;font-weight:bold;color:#00e676;">--:--:--</div>
  </div>
  <div style="width:1px;height:35px;background:#262730;"></div>
  <div style="text-align:center;">
    <div style="font-size:11px;color:#9ca3af;">FECHAMENTO VELA M5</div>
    <div id="cnt" style="font-size:26px;font-weight:bold;color:#ffab00;">--:--</div>
  </div>
</div>
<script>
setInterval(function(){
  const d = new Date();
  const s = d.toLocaleTimeString("pt-BR",{timeZone:"America/Sao_Paulo",hour12:false});
  document.getElementById("rel").innerText = s;
  const p = s.split(":");
  const mr = 4 - (parseInt(p[1],10) % 5);
  const sr = 59 - parseInt(p[2],10);
  const el = document.getElementById("cnt");
  el.innerText = String(mr).padStart(2,"0") + ":" + String(sr).padStart(2,"0");
  el.style.color = ((mr*60+sr) <= 20) ? "#ff3b30" : "#ffab00";
}, 1000);
</script>
"""
components.html(relogio_html, height=95)

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"].strip())
MOEDAS = {"Bitcoin (BTC/USD)":"BTC/USD","Ethereum (ETH/USD)":"ETH/USD","Solana (SOL/USD)":"SOL/USD","Ripple (XRP/USD)":"XRP/USD","Dogecoin (DOGE/USD)":"DOGE/USD"}

def verificar_mercado():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    aberto = not (agora.weekday() >= 5 or agora.hour >= 18 or agora.hour < 8)
    return aberto, agora

def segundos_gatilho():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    prox = (agora + timedelta(minutes=(5 - agora.minute % 5))).replace(second=0, microsecond=0)
    gatilho = prox - timedelta(seconds=20)
    if agora >= gatilho:
        gatilho += timedelta(minutes=5)
        prox += timedelta(minutes=5)
    return max(0, int((gatilho - agora).total_seconds())), prox.strftime("%H:%M:%S")

def obter_dados():
    ex = ccxt.kraken()
    res = {}
    for nome, par in MOEDAS.items():
        df = pd.DataFrame(ex.fetch_ohlcv(par, timeframe='5m', limit=50), columns=['t','o','h','l','c','v'])
        delta = df['c'].diff()
        rs = delta.clip(lower=0).ewm(com=13, adjust=False).mean() / (-delta.clip(upper=0)).ewm(com=13, adjust=False).mean()
        df['RSI'] = 100 - (100 / (1 + rs))
        df['E9'] = df['c'].ewm(span=9, adjust=False).mean()
        df['E21'] = df['c'].ewm(span=21, adjust=False).mean()
        mid = df['c'].rolling(20).mean()
        std = df['c'].rolling(20).std()
        macd = df['c'].ewm(span=12, adjust=False).mean() - df['c'].ewm(span=26, adjust=False).mean()
        sig = macd.ewm(span=9, adjust=False).mean()
        u, ant = df.iloc[-1], df.iloc[-2]
        casas = 4 if ("XRP" in par or "DOGE" in par) else 2
        bb = "TOPO" if u['c'] >= (mid.iloc[-1] + 2*std.iloc[-1]) else ("FUNDO" if u['c'] <= (mid.iloc[-1] - 2*std.iloc[-1]) else "MEIO")
        res[nome] = {
            "preco": round(u['c'], casas),
            "var": round(((u['c'] - ant['c']) / ant['c']) * 100, 2),
            "rsi": round(u['RSI'], 1),
            "ema": "ALTA" if u['E9'] > u['E21'] else "BAIXA",
            "bb": bb,
            "macd": "ALTA" if macd.iloc[-1] > sig.iloc[-1] else "BAIXA"
        }
    return res

def analisar_ia(dados, noticias):
    txt = "".join([f"\n{k}: ${v['preco']} | Var:{v['var']}% | RSI:{v['rsi']} | EMA:{v['ema']} | BB:{v['bb']} | MACD:{v['macd']}" for k,v in dados.items()])
    prompt = (
        "Analista institucional IQ Option M5. Escolha a MELHOR ENTRADA entre BTC, ETH, SOL, XRP e DOGE. "
        "So de CONFIANCA >= 75% se RSI, Bollinger (TOPO/FUNDO), EMA e MACD alinharem. Senao, mantenha < 70% e mande AGUARDAR.\n"
        f"DADOS:{txt}\nNOTICIAS:{noticias}\n"
        "Formato exato:\nMELHOR_MOEDA: [Moeda]\nACAO: [COMPRA / VENDA / AGUARDAR]\nCONFIANCA: [0 a 100]%\nMOTIVO: [1 linha]"
    )
    return client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt).text

aberto, agora_br = verificar_mercado()
if not aberto:
    st.warning(f"⚠️ **ALERTA OTC ({agora_br.strftime('%H:%M:%S')}):** Provavel OTC na IQ Option. Nao opere se tiver *(OTC)*!")
else:
    st.success(f"✅ **MERCADO ABERTO ({agora_br.strftime('%H:%M:%S')}):** Ativos reais disponiveis.")

c1, c2 = st.columns([2, 1])
btn = c1.button("⚡ TESTAR VARREDURA AGORA", use_container_width=True)
auto = c2.toggle("⏱️ Piloto Automatico M5 (15s antes)", value=False)

if auto:
    esp, hv = segundos_gatilho()
    if esp > 2:
        st.info(f"⏳ Disparando **15s antes das {hv}** (faltam **{esp}s**)...")
        b = st.progress(0)
        for i in range(esp):
            time.sleep(1)
            b.progress(min(100, int(((i+1)/esp)*100)))
        st.rerun()

if btn or auto:
    caixa = st.empty()
    with caixa.container():
        with st.spinner("⚡ Analisando as 5 moedas..."):
            dados = obter_dados()
            noti = " | ".join([e.title for e in feedparser.parse("https://cointelegraph.com.br").entries[:4]])
            try:
                ver = analisar_ia(dados, noti)
                m = re.search(r"CONFIANCA:\s*(\d+)", ver)
                conf = int(m.group(1)) if m else 0
                if "COMPRA" in ver and conf >= 75:
                    st.success(f"🟢 **COMPRA LIBERADA (BOTAO VERDE / ACIMA) — {conf}%**")
                elif "VENDA" in ver and conf >= 75:
                    st.error(f"🔴 **VENDA LIBERADA (BOTAO VERMELHO / ABAIXO) — {conf}%**")
                else:
                    st.warning(f"🟡 **AGUARDAR — SEM ENTRADA CLARA ({conf}%)**")
                st.code(ver)
            except Exception as e:
                st.error(f"Erro: {e}")

            cols = st.columns(5)
            for i, (k, v) in enumerate(dados.items()):
                cols[i].metric(k.split()[0], f"${v['preco']}", f"{v['var']}%")
                cols[i].caption(f"RSI: {v['rsi']} | {v['ema']}")

        av = st.empty()
        for s in range(30, 0, -1):
            av.caption(f"🧹 Este sinal apaga em **{s}s** para evitar entrada atrasada...")
            time.sleep(1)
    caixa.empty()
    st.rerun()

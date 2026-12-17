import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import pandas as pd
import feedparser
from google import genai
from datetime import datetime, timedelta
import pytz
import re
import time

st.set_page_config(page_title="Ultra Sniper Voz M5 — Igor", page_icon="🎙️", layout="wide")
st.title("🎙️ Ultra Sniper M5 — Assistente de Voz (Igor)")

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

# --- FUNCAO DE VOZ EM PORTUGUES ---
def falar_sinal(frase):
    voz_html = f"""
    <script>
    window.speechSynthesis.cancel();
    const fala = new SpeechSynthesisUtterance("{frase}");
    fala.lang = 'pt-BR';
    fala.rate = 1.05;
    fala.pitch = 1.0;
    window.speechSynthesis.speak(fala);
    </script>
    """
    components.html(voz_html, height=0)

# --- TRADUTOR DE PRONUNCIA DIRETA ---
def formatar_fala_par(nome_ativo):
    mapa_fala = {
        "EUR/JPY": "Euro J P Y",
        "USD/JPY": "U S D J P Y",
        "AUD/CAD": "A U D CAD",
        "NZD/CAD": "N Z D CAD",
        "EUR/USD": "Euro U S D",
        "GBP/USD": "G B P U S D",
        "Bitcoin": "Bitcoin",
        "Ethereum": "Ethereum"
    }
    for chave, pronuncia in mapa_fala.items():
        if chave.lower() in nome_ativo.lower():
            return pronuncia
    return nome_ativo.replace("/", " ")

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"].strip())

ATIVOS = {
    "EUR/JPY": "EURJPY=X",
    "USD/JPY": "USDJPY=X",
    "AUD/CAD": "AUDCAD=X",
    "Bitcoin": "BTC-USD",
    "Ethereum": "ETH-USD"
}

def verificar_mercado():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    aberto = not (agora.weekday() >= 5 or agora.hour >= 17 or agora.hour < 8)
    return aberto, agora

def segundos_gatilho():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    prox = (agora + timedelta(minutes=(5 - agora.minute % 5))).replace(second=0, microsecond=0)
    gatilho = prox - timedelta(seconds=20)
    if agora >= gatilho:
        gatilho += timedelta(minutes=5)
        prox += timedelta(minutes=5)
    return max(0, int((gatilho - agora).total_seconds())), prox.strftime("%H:%M:%S")

def obter_dados_5_favoritos():
    res = {}
    for nome, ticker in ATIVOS.items():
        df = yf.download(ticker, period="1d", interval="5m", progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        c, h, l, o = df['Close'], df['High'], df['Low'], df['Open']
        
        delta = c.diff()
        rs = delta.clip(lower=0).ewm(com=13, adjust=False).mean() / (-delta.clip(upper=0)).ewm(com=13, adjust=False).mean()
        rsi = round(float((100 - (100 / (1 + rs))).iloc[-1]), 1)
        
        e9 = c.ewm(span=9, adjust=False).mean().iloc[-1]
        e21 = c.ewm(span=21, adjust=False).mean().iloc[-1]
        mid = c.rolling(20).mean().iloc[-1]
        std = c.rolling(20).std().iloc[-1]
        
        macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
        sig = macd.ewm(span=9, adjust=False).mean()
        
        u_c, u_h, u_l, u_o = float(c.iloc[-1]), float(h.iloc[-1]), float(l.iloc[-1]), float(o.iloc[-1])
        corpo = abs(u_c - u_o) + 1e-9
        pavio_sup = u_h - max(u_c, u_o)
        pavio_inf = min(u_c, u_o) - u_l
        rejeicao = "REJEICAO TOPO" if pavio_sup > corpo * 1.5 else ("REJEICAO FUNDO" if pavio_inf > corpo * 1.5 else "VELA CHEIA")

        casas = 2 if ("Bitcoin" in nome or "Ethereum" in nome) else (3 if "JPY" in nome else 5)
        bb = "TOPO" if u_c >= (mid + 2*std) else ("FUNDO" if u_c <= (mid - 2*std) else "MEIO")
        
        res[nome] = {
            "preco": round(u_c, casas),
            "var": round(((u_c - float(c.iloc[-2])) / float(c.iloc[-2])) * 100, 3),
            "rsi": rsi,
            "ema": "ALTA" if e9 > e21 else "BAIXA",
            "bb": bb,
            "macd": "ALTA" if macd.iloc[-1] > sig.iloc[-1] else "BAIXA",
            "pavio": rejeicao
        }
    return res

def analisar_ia(dados, noticias):
    txt = "".join([f"\n{k}: {v['preco']} | Var:{v['var']}% | RSI:{v['rsi']} | EMA:{v['ema']} | BB:{v['bb']} | MACD:{v['macd']} | Vela:{v['pavio']}" for k,v in dados.items()])
    prompt = (
        "Algoritmo institucional M5 (Pocket Option). Analise os 5 ativos favoritos: EUR/JPY, USD/JPY, AUD/CAD, Bitcoin e Ethereum. "
        "Escolha a MELHOR ENTRADA para a proxima vela de 5 minutos. "
        "So de CONFIANCA >= 75% se houver alinhamento forte (RSI extremo + Bollinger TOPO/FUNDO ou Rejeicao de Pavio + EMA/MACD). "
        "Se o mercado estiver sem forca, mantenha < 70% e responda AGUARDAR.\n"
        f"DADOS M5:{txt}\nNOTICIAS:{noticias}\n"
        "Formato exato:\nMELHOR_ATIVO: [Nome exato: EUR/JPY, USD/JPY, AUD/CAD, Bitcoin ou Ethereum]\nACAO: [COMPRA / VENDA / AGUARDAR]\nCONFIANCA: [0 a 100]%\nMOTIVO: [1 linha direta]"
    )
    return client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt).text

aberto, agora_br = verificar_mercado()
if not aberto:
    st.warning(f"⚠️ **ALERTA OTC ({agora_br.strftime('%H:%M:%S')}):** Mercado Forex fechado! Cuidado com ativos *(OTC)* na Pocket Option.")
else:
    st.success(f"✅ **MERCADO ABERTO ({agora_br.strftime('%H:%M:%S')}):** Analisando EUR/JPY, USD/JPY, AUD/CAD, Bitcoin e Ethereum.")

c1, c2, c3 = st.columns([2, 1, 1])
btn = c1.button("⚡ ESCANEAR AGORA", use_container_width=True)
auto = c2.toggle("⏱️ Piloto M5 (15s antes)", value=False)
if c3.button("🔊 Testar Voz", use_container_width=True):
    falar_sinal("Atencao Igor! Comprar Euro J P Y agora! Sistema de voz pronto.")

if auto:
    esp, hv = segundos_gatilho()
    if esp > 2:
        st.info(f"⏳ **Aguardando fechamento da vela das {hv}** (faltam **{esp}s**)...")
        time.sleep(esp)
        st.rerun()

if btn or auto:
    caixa = st.empty()
    with caixa.container():
        with st.spinner("⚡ Analisando EUR/JPY, USD/JPY, AUD/CAD, Bitcoin e Ethereum..."):
            try:
                dados = obter_dados_5_favoritos()
                noti = " | ".join([e.title for e in feedparser.parse("https://cointelegraph.com.br").entries[:4]])
                ver = analisar_ia(dados, noti)
                
                m = re.search(r"CONFIANCA:\s*(\d+)", ver)
                conf = int(m.group(1)) if m else 0
                
                m_ativo = re.search(r"MELHOR_ATIVO:\s*(.+)", ver)
                ativo_bruto = m_ativo.group(1).strip() if m_ativo else "o ativo"
                ativo_falado = formatar_fala_par(ativo_bruto)

                if "COMPRA" in ver and conf >= 75:
                    falar_sinal(f"Atencao Igor! Comprar {ativo_falado} agora! Confianca de {conf} por cento.")
                    st.success(f"🟢 **COMPRA LIBERADA (BOTAO VERDE) — {conf}%**")
                elif "VENDA" in ver and conf >= 75:
                    falar_sinal(f"Atencao Igor! Vender {ativo_falado} agora! Confianca de {conf} por cento.")
                    st.error(f"🔴 **VENDA LIBERADA (BOTAO VERMELHO) — {conf}%**")
                else:
                    st.warning(f"🟡 **AGUARDAR — SEM ENTRADA CLARA ({conf}%)**")
                st.code(ver)

                cols = st.columns(5)
                for i, (k, v) in enumerate(dados.items()):
                    cols[i].metric(k, f"{v['preco']}", f"{v['var']}%")
                    cols[i].caption(f"RSI: {v['rsi']} | {v['pavio']}")
            except Exception as e:
                st.error(f"⚠️ Falha temporaria na leitura: {e}")

        time.sleep(30)
    caixa.empty()
    st.rerun()

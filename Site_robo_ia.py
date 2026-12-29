import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
import pandas as pd
from google import genai
from datetime import datetime, timedelta
import pytz
import re
import time

st.set_page_config(page_title="Ultra Sniper Voz M5 — Igor", page_icon="🎙️", layout="wide")
st.title("🎙️ Ultra Sniper M5 — Piloto Automático (Igor)")

if "historico_entradas" not in st.session_state:
    st.session_state.historico_entradas = []

relogio_html = """
<div id="painel-topo" style="background:#0e1117;border:1px solid #262730;border-radius:12px;padding:14px;display:flex;justify-content:space-around;align-items:center;font-family:monospace;color:#fff;margin-bottom:10px;cursor:pointer;">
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

let audioDestravado = false;
document.addEventListener('click', function() {
  if (!audioDestravado) {
    const u = new SpeechSynthesisUtterance("");
    window.speechSynthesis.speak(u);
    audioDestravado = true;
  }
}, { once: true });
</script>
"""
components.html(relogio_html, height=95)

def falar_sinal(frase):
    voz_html = f"""
    <script>
    window.speechSynthesis.cancel();
    const fala = new SpeechSynthesisUtterance("{frase}");
    fala.lang = 'pt-BR';
    fala.rate = 1.05;
    window.speechSynthesis.speak(fala);
    </script>
    """
    components.html(voz_html, height=0)

def formatar_fala_par(nome_ativo):
    mapa = {
        "BTC/USD": "Bitcoin",
        "SOL/USD": "Solana",
        "ETH/USD": "Ethereum",
        "AVAX/USD": "Avax",
        "XRP/USD": "X R P"
    }
    for k, v in mapa.items():
        if k.lower() in nome_ativo.lower():
            return v
    return nome_ativo.replace("/", " ")

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"].strip())

ATIVOS = {
    "BTC/USD": "BTC-USD",
    "SOL/USD": "SOL-USD",
    "ETH/USD": "ETH-USD",
    "AVAX/USD": "AVAX-USD",
    "XRP/USD": "XRP-USD"
}

def verificar_mercado():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    aberto = True
    return aberto, agora

def segundos_gatilho():
    agora = datetime.now(pytz.timezone('America/Sao_Paulo'))
    prox = (agora + timedelta(minutes=(5 - agora.minute % 5))).replace(second=0, microsecond=0)
    gatilho = prox - timedelta(seconds=24)
    if agora >= gatilho:
        gatilho += timedelta(minutes=5)
        prox += timedelta(minutes=5)
    return max(0, int((gatilho - agora).total_seconds())), prox.strftime("%H:%M:%S")
def obter_dados_rapido():
    tickers = list(ATIVOS.values())
    df_all = yf.download(tickers, period="1d", interval="5m", group_by="ticker", progress=False)
    res = {}
    for nome, ticker in ATIVOS.items():
        df = df_all[ticker].dropna()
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
        rejeicao = "REJEICAO TOPO" if pavio_sup > corpo * 1.3 else ("REJEICAO FUNDO" if pavio_inf > corpo * 1.3 else "TENDENCIA")
        casas = 4 if "XRP" in nome else 2
        bb = "TOPO" if u_c >= (mid + 1.8*std) else ("FUNDO" if u_c <= (mid - 1.8*std) else "MEIO")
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

def analisar_ia(dados):
    txt = "".join([f"\n{k}: {v['preco']} | Var:{v['var']}% | RSI:{v['rsi']} | EMA:{v['ema']} | BB:{v['bb']} | MACD:{v['macd']} | Vela:{v['pavio']}" for k,v in dados.items()])
    prompt = (
        "Voce e um analista institucional M5. Compare BTC/USD, SOL/USD, ETH/USD, AVAX/USD e XRP/USD. "
        "Escolha o ativo com MELHOR PROBABILIDADE para a proxima vela de 5 minutos (que abre em 15 segundos). "
        "Se houver confluencia de tendencia (EMA + MACD na mesma direcao) ou reversao (RSI < 38 / > 62 ou BB TOPO/FUNDO ou Rejeicao de Pavio), "
        "de sinal de COMPRA ou VENDA com CONFIANCA entre 70% e 88%. So responda AGUARDAR se todos os 5 estiverem totalmente travados sem direcao.\n"
        f"DADOS M5:{txt}\n"
        "Formato exato:\nMELHOR_ATIVO: [BTC/USD, SOL/USD, ETH/USD, AVAX/USD ou XRP/USD]\nACAO: [COMPRA / VENDA / AGUARDAR]\nCONFIANCA: [0 a 100]%\nMOTIVO: [1 linha curta]"
    )
    return client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt).text

def buscar_preco_atual_ativo(ativo):
    ticker = ATIVOS.get(ativo)
    if not ticker:
        return None
    df = yf.download(ticker, period="1d", interval="1m", progress=False)
    if df.empty:
        return None
    close_col = df['Close']
    if isinstance(close_col, pd.DataFrame):
        close_col = close_col.iloc[:, 0]
    casas = 4 if "XRP" in ativo else 2
    return round(float(close_col.dropna().iloc[-1]), casas)

def conferir_entradas_pendentes():
    agora_dt = datetime.now(pytz.timezone('America/Sao_Paulo'))
    for item in st.session_state.historico_entradas:
        if item["Resultado"] == "⏳ Em andamento" and agora_dt >= item["fechamento_dt"]:
            preco_fim = buscar_preco_atual_ativo(item["Ativo"])
            if preco_fim is not None:
                preco_ini = float(item["Preço Entrada"])
                item["Preço Fechamento"] = preco_fim
                if item["Direção"] == "COMPRA":
                    item["Resultado"] = "✅ ACERTO" if preco_fim > preco_ini else "❌ ERRO"
                elif item["Direção"] == "VENDA":
                    item["Resultado"] = "✅ ACERTO" if preco_fim < preco_ini else "❌ ERRO"

def registrar_nova_entrada(ativo, direcao, preco_entrada, conf, agora_dt):
    minutos_faltando = 5 - (agora_dt.minute % 5)
    abertura_vela = (agora_dt + timedelta(minutes=minutos_faltando)).replace(second=0, microsecond=0)
    if (abertura_vela - agora_dt).total_seconds() > 180:
        abertura_vela = agora_dt.replace(second=0, microsecond=0)
    fechamento_vela = abertura_vela + timedelta(minutes=5)
    chave = f"{ativo}_{abertura_vela.strftime('%H:%M')}"
    if not any(x["chave"] == chave for x in st.session_state.historico_entradas):
        st.session_state.historico_entradas.insert(0, {
            "chave": chave,
            "fechamento_dt": fechamento_vela,
            "Vela": f"{abertura_vela.strftime('%H:%M')} → {fechamento_vela.strftime('%H:%M')}",
            "Ativo": ativo,
            "Direção": direcao,
            "Confiança": f"{conf}%",
            "Preço Entrada": preco_entrada,
            "Preço Fechamento": "-",
            "Resultado": "⏳ Em andamento"
        })

def mostrar_placar_entradas():
    conferir_entradas_pendentes()
    hist = st.session_state.historico_entradas
    acertos = sum(1 for x in hist if x["Resultado"] == "✅ ACERTO")
    erros = sum(1 for x in hist if x["Resultado"] == "❌ ERRO")
    total_finalizadas = acertos + erros
    assertividade = round((acertos / total_finalizadas) * 100, 1) if total_finalizadas > 0 else 0.0
    st.markdown("---")
    st.subheader("📊 Placar de Entradas M5 (Acertos e Erros)")
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("✅ Acertos", acertos)
    p2.metric("❌ Erros", erros)
    p3.metric("🎯 Assertividade", f"{assertividade}%")
    if p4.button("🗑️ Zerar Placar", use_container_width=True):
        st.session_state.historico_entradas = []
        st.rerun()
    if hist:
        df_hist = pd.DataFrame(hist)[["Vela", "Ativo", "Direção", "Confiança", "Preço Entrada", "Preço Fechamento", "Resultado"]]
        st.dataframe(df_hist, use_container_width=True, hide_index=True)
    else:
        st.caption("Nenhuma entrada registrada ainda. Quando o robô liberar COMPRA ou VENDA, ela aparecerá aqui automaticamente.")
aberto, agora_br = verificar_mercado()
st.success(f"✅ **MERCADO CRIPTO 24/7 ({agora_br.strftime('%H:%M:%S')}):** BTC/USD, SOL/USD, ETH/USD, AVAX/USD e XRP/USD.")

c1, c2, c3 = st.columns([2, 1, 1])
btn = c1.button("⚡ ESCANEAR AGORA", use_container_width=True)
auto = c2.toggle("⏱️ Piloto M5 (LIGADO)", value=True)
if c3.button("🔊 Liberar Som", use_container_width=True):
    falar_sinal("Igor, som liberado e piloto automatico rodando!")

if auto:
    esp, hv = segundos_gatilho()
    if esp > 2:
        st.info(f"⏳ **Piloto Automático Rodando!** Próximo disparo de voz e sinal **15 segundos antes das {hv}** (faltam **{esp}s**)...")
        mostrar_placar_entradas()
        time.sleep(esp)
        st.rerun()

if btn or auto:
    caixa = st.empty()
    with caixa.container():
        with st.spinner("⚡ Calculando entrada rapida..."):
            try:
                dados = obter_dados_rapido()
                agora_exec = datetime.now(pytz.timezone('America/Sao_Paulo'))
                ver = analisar_ia(dados)
                m = re.search(r"CONFIANCA:\s*(\d+)", ver)
                conf = int(m.group(1)) if m else 0
                m_ativo = re.search(r"MELHOR_ATIVO:\s*(.+)", ver)
                ativo_bruto = m_ativo.group(1).strip() if m_ativo else "o ativo"
                ativo_falado = formatar_fala_par(ativo_bruto)
                ativo_identificado = next((k for k in ATIVOS.keys() if k.lower() in ativo_bruto.lower()), None)
                if "ACAO: COMPRA" in ver and conf >= 68:
                    falar_sinal(f"Atencao Igor! Comprar {ativo_falado} em 15 segundos! Confianca de {conf} por cento.")
                    st.success(f"🟢 COMPRA LIBERADA ({ativo_bruto}) — {conf}%")
                    if ativo_identificado:
                        preco_real = buscar_preco_atual_ativo(ativo_identificado) or dados[ativo_identificado]["preco"]
                        registrar_nova_entrada(ativo_identificado, "COMPRA", preco_real, conf, agora_exec)
                elif "ACAO: VENDA" in ver and conf >= 68:
                    falar_sinal(f"Atencao Igor! Vender {ativo_falado} em 15 segundos! Confianca de {conf} por cento.")
                    st.error(f"🔴 VENDA LIBERADA ({ativo_bruto}) — {conf}%")
                    if ativo_identificado:
                        preco_real = buscar_preco_atual_ativo(ativo_identificado) or dados[ativo_identificado]["preco"]
                        registrar_nova_entrada(ativo_identificado, "VENDA", preco_real, conf, agora_exec)
                else:
                    st.warning(f"🟡 AGUARDAR — SEM ENTRADA CLARA ({conf}%)")
                st.code(ver)
                cols = st.columns(5)
                for i, (k, v) in enumerate(dados.items()):
                    cols[i].metric(k, f"{v['preco']}", f"{v['var']}%")
                    cols[i].caption(f"RSI: {v['rsi']} | {v['pavio']}")
            except Exception as e:
                st.error(f"⚠️ Falha temporaria: {e}")
        mostrar_placar_entradas()
        time.sleep(28)
    caixa.empty()
    st.rerun()

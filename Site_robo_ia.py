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
st.title("⏱️ Ultra Radar Sniper M5 — Sincronizado com a Vela")

relogio_html = (
    '<div style="background: #0e1117; border: 1px solid #262730; border-radius: 12px; padding: 14px; display: flex; justify-content: space-around; align-items: center; font-family: monospace; color: #ffffff; margin-bottom: 10px;">'
    '<div style="text-align: center;">'
    '<div style="font-size: 11px; color: #9ca3af; text-transform: uppercase;">Horario Oficial (Brasilia)</div>'
    '<div id="relogio-vivo" style="font-size: 26px; font-weight: bold; color: #00e676;">--:--:--</div>'
    '</div>'
    '<div style="width: 1px; height: 35px; background: #262730;"></div>'
    '<div style="text-align: center;">'
    '<div style="font-size: 11px; color: #9ca3af; text-transform: uppercase;">Fechamento Vela M5</div>'
    '<div id="contador-vela" style="font-size: 26px; font-weight: bold; color: #ffab00;">--:--</div>'
    '</div>'
    '</div>'
    '<script>'
    'function atualizarRelogio() {'
    'const agora = new Date();'
    'const opcoes = { timeZone: "America/Sao_Paulo", hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" };'
    'const horaStr = agora.toLocaleTimeString("pt-BR", opcoes);'
    'document.getElementById("relogio-vivo").innerText = horaStr;'
    'const partes = horaStr.split(":");'
    'const min = parseInt(partes[1], 10);'
    'const seg = parseInt(partes[2], 10);'
    'const minRestantes = 4 - (min % 5);'
    'const segRestantes = 59 - seg;'
    'const totalSeg = (minRestantes * 60) + segRestantes;'
    'const mFormat = String(minRestantes).padStart(2, "0");'
    'const sFormat = String(segRestantes).padStart(2, "0");'
    'const elContador = document.getElementById("contador-vela");'
    'elContador.innerText = mFormat + ":" + sFormat;'
    'elContador.style.color = (totalSeg <= 20) ? "#ff3b30" : "#ffab00";'
    '}'
    'setInterval(atualizarRelogio, 1000);'
    'atualizarRelogio();'
    '</script>'
)
components.html(relogio_html, height=95)

GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"].strip()
client = genai.Client(api_key=GEMINI_API_KEY)

MOEDAS = {
    "Bitcoin (BTC/USD)": "BTC/USD",
    "Ethereum (ETH/USD)": "ETH/USD",
    "Solana (SOL/USD)": "SOL/USD",
    "Ripple (XRP/USD)": "XRP/USD",
    "Dogecoin (DOGE/USD)": "DOGE/USD"
}

def verificar_mercado_aberto():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    if agora.weekday() >= 5 or (agora.hour >= 18 or agora.hour < 8):
        return False, agora
    return True, agora

def segundos_para_gatilho_m5():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    minutos_faltando = 5 - (agora.minute % 5)
    proximo_fechamento = (agora + timedelta(minutes=minutos_faltando)).replace(second=0, microsecond=0)
    horario_gatilho = proximo_fechamento - timedelta(seconds=20)
    if agora >= horario_gatilho:
        horario_gatilho += timedelta(minutes=5)
        proximo_fechamento += timedelta(minutes=5)
    espera_segundos = (horario_gatilho - agora).total_seconds()
    return max(0, int(espera_segundos)), proximo_fechamento.strftime("%H:%M:%S")

def calcular_indicadores(df):
    delta = df['close'].diff()
    gain = delta.clip(lower=0)
    loss = -1 * delta.clip(upper=0)
    ema_gain = gain.ewm(com=13, adjust=False).mean()
    ema_loss = loss.ewm(com=13, adjust=False).mean()
    rs = ema_gain / ema_loss
    df['RSI'] = 100 - (100 / (1 + rs))
    df['EMA_9'] = df['close'].ewm(span=9, adjust=False).mean()
    df['EMA_21'] = df['close'].ewm(span=21, adjust=False).mean()
    df['BB_MID'] = df['close'].rolling(window=20).mean()
    df['BB_STD'] = df['close'].rolling(window=20).std()
    df['BB_UP'] = df['BB_MID'] + (df['BB_STD'] * 2)
    df['BB_LOW'] = df['BB_MID'] - (df['BB_STD'] * 2)
    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_SIGNAL'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['VOL_MEDIA'] = df['volume'].rolling(window=20).mean()
    return df

def obter_dados_ultra():
    exchange = ccxt.kraken()
    relatorio = {}
    for nome, par in MOEDAS.items():
        velas = exchange.fetch_ohlcv(par, timeframe='5m', limit=60)
        df = pd.DataFrame(velas, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df = calcular_indicadores(df)
        u = df.iloc[-1]
        ant = df.iloc[-2]
        variacao_5m = ((u['close'] - ant['close']) / ant['close']) * 100
        casas = 4 if ("XRP" in par or "DOGE" in par) else 2
        if u['close'] >= u['BB_UP']:
            pos_bb = "ROMPENDO TOPO (Sobrecompra Extrema)"
        elif u['close'] <= u['BB_LOW']:
            pos_bb = "ROMPENDO FUNDO (Sobrevenda Extrema)"
        else:
            pos_bb = "DENTRO DO CANAL"
        vol_ratio = round(u['volume'] / u['VOL_MEDIA'], 2) if u['VOL_MEDIA'] > 0 else 1.0
        relatorio[nome] = {
            "preco": round(u['close'], casas),
            "variacao": round(variacao_5m, 2),
            "rsi": round(u['RSI'], 1),
            "ema_9": round(u['EMA_9'], casas),
            "ema_21": round(u['EMA_21'], casas),
            "tendencia_ema": "ALTA" if u['EMA_9'] > u['EMA_21'] else "BAIXA",
            "bollinger": pos_bb,
            "macd_status": "ALTA" if u['MACD'] > u['MACD_SIGNAL'] else "BAIXA",
            "volume_forca": f"{vol_ratio}x"
        }
    return relatorio

def obter_noticias():
    feed = feedparser.parse("https://cointelegraph.com.br")
    manchetes = [entry.title for entry in feed.entries[:6]]
    return "\n- ".join(manchetes) if manchetes else "Sem noticias criticas."

def analisar_ultra_ia(dados_moedas, noticias):
    resumo_tecnico = ""
    for nome, d in dados_moedas.items():
        resumo_tecnico += (
            f"\n[{nome}] Preco: ${d['preco']} | Var5m: {d['variacao']}% | "
            f"RSI: {d['rsi']} | EMA: {d['tendencia_ema']} | Bollinger: {d['bollinger']} | "
            f"MACD: {d['macd_status']} | Vol: {d['volume_forca']}"
        )
    prompt = (
        "Voce e um algoritmo institucional para Opcoes Binarias M5 (IQ Option). "
        "Analise BTC, ETH, SOL, XRP e DOGE abaixo e escolha a MELHOR ENTRADA para a proxima vela M5. "
        "So de CONFIANCA acima de 75% se houver alinhamento forte de RSI, Bollinger, MACD e Volume. "
        "Caso contrario, mantenha abaixo de 70% e responda AGUARDAR.\n\n"
        f"DADOS M5:{resumo_tecnico}\n\nNOTICIAS:\n- {noticias}\n\n"
        "Responda EXATAMENTE neste formato:\n"
        "MELHOR_MOEDA: [Nome da moeda]\n"
        "ACAO: [COMPRA / VENDA / AGUARDAR]\n"
        "CONFIANCA: [0 a 100]%\n"
        "GATILHO: [Explicacao curta em 2 linhas]\n"
        "RANKING_GERAL: [Resumo das outras 4 moedas]"
    )
    resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    return resposta.text

mercado_aberto, agora_br = verificar_mercado_aberto()
hora_str = agora_br.strftime("%d/%m %H:%M:%S")

if not mercado_aberto:
    st.warning(f"⚠️ **ALERTA OTC ({hora_str}):** Horario provavel de OTC na IQ Option. Nao opere se estiver escrito *(OTC)*!")
else:
    st.success(f"✅ **MERCADO ABERTO ({hora_str}):** Ativos reais disponiveis na IQ Option.")

col1, col2 = st.columns([2, 1])
with col1:
    executar_agora = st.button("⚡ TESTAR VARREDURA IMEDIATA AGORA", use_container_width=True)
with col2:
    piloto_m5 = st.toggle("⏱️ Piloto Automatico M5 (15s antes)", value=False)

if piloto_m5:
    segundos_espera, hora_vela = segundos_para_gatilho_m5()
    if segundos_espera > 2:
        st.info(f"⏳ **Radar Sincronizado!** Disparando **15s antes das {hora_vela}** (faltam **{segundos_espera}s**)...")
        barra = st.progress(0)
        for i in range(segundos_espera):
            time.sleep(1)
            barra.progress(min(100, int(((i + 1) / segundos_espera) * 100)))
        st.rerun()

if executar_agora or piloto_m5:
    painel_resultado = st.empty()
    with painel_resultado.container():
        with st.spinner("⚡ Analisando fechamento da vela M5 nas 5 moedas..."):
            dados = obter_dados_ultra()
            noticias = obter_noticias()
            try:
                veredito = analisar_ultra_ia(dados, noticias)
                match_conf = re.search(r"CONFIANCA:\s*(\d+)", veredito)
                confianca = int(match_conf.group(1)) if match_conf else 0
                
                is_compra = ("COMPRA" in veredito) and confianca >= 75
                is_venda = ("VENDA" in veredito) and confianca >= 75

                st.divider()
                st.subheader(f"🎯 Alvo Selecionado ({datetime.now(pytz.timezone('America/Sao_Paulo')).strftime('%H:%M:%S')})")

                if is_compra:
                    st.success(f"🟢 **COMPRA LIBERADA (BOTAO VERDE / ACIMA) — CONFIANCA: {confianca}%**")
                    st.code(veredito)
                elif is_venda:
                    st.error(f"🔴 **VENDA LIBERADA (BOTAO VERMELHO / ABAIXO) — CONFIANCA: {confianca}%**")
                    st.code(veredito)
                else:
                    st.warning(f"🟡 **AGUARDAR — SEM ENTRADA CLARA (Max: {confianca}%)**")
                    st.code(veredito)
            except Exception as e:
                st.error(f"⚠️ Erro na analise: {e}")

            st.divider()
            st.subheader("📊 Raio-X das 5 Moedas (M5)")
            cols = st.columns(5)
            for idx, (nome, d) in enumerate(dados.items()):
                with cols[idx]:
                    st.metric(label=nome.split()[0], value=f"${d['preco']}", delta=f"{d['variacao']}%")
    st.caption(f"RSI: {d['rsi']} | Vol: {d['volume_forca']}")
aviso_validade = st.empty()
for seg_rest in range(30, 0, -1):
aviso_validade.caption(f"🧹 Este sinal expira e sera apagado automaticamente em {seg_rest} segundos...")
time.sleep(1)
painel_resultado.empty()
st.rerun()

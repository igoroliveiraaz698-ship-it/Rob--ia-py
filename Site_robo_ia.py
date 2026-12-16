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

# --- CONFIGURAÇÃO DA PÁGINA WEB ---
st.set_page_config(page_title="Ultra Radar Sniper M5 — Ao Vivo", page_icon="⏱️", layout="wide")
st.title("⏱️ Ultra Radar Sniper M5 — Sincronizado com a Vela")

# --- RELÓGIO DIGITAL AO VIVO + CRONÔMETRO DA VELA M5 ---
relogio_html = """
<div style="background: #0e1117; border: 1px solid #262730; border-radius: 12px; padding: 14px; display: flex; justify-content: space-around; align-items: center; font-family: 'Courier New', monospace; color: #ffffff; margin-bottom: 10px;">
    <div style="text-align: center;">
        <div style="font-size: 11px; color: #9ca3af; text-transform: uppercase; letter-spacing: 1px;">Horário Oficial (Brasília)</div>
        <div id="relogio-vivo" style="font-size: 26px; font-weight: bold; color: #00e676;">--:--:--</div>
    </div>
    <div style="width: 1px; height: 35px; background: #262730;"></div>
    <div style="text-align: center;">
        <div style="font-size: 11px; color: #9ca3af; text-transform: uppercase; letter-spacing: 1px;">Fechamento Vela M5</div>
        <div id="contador-vela" style="font-size: 26px; font-weight: bold; color: #ffab00;">--:--</div>
    </div>
</div>

<script>
function atualizarRelogio() {
    const agora = new Date();
    const opcoes = { timeZone: 'America/Sao_Paulo', hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' };
    const horaStr = agora.toLocaleTimeString('pt-BR', opcoes);
    document.getElementById('relogio-vivo').innerText = horaStr;

    const partes = horaStr.split(':');
    const min = parseInt(partes[1], 10);
    const seg = parseInt(partes[2], 10);

    const minRestantes = 4 - (min % 5);
    const segRestantes = 59 - seg;
    const totalSeg = (minRestantes * 60) + segRestantes;

    const mFormat = String(minRestantes).padStart(2, '0');
    const sFormat = String(segRestantes).padStart(2, '0');
    const elContador = document.getElementById('contador-vela');
    elContador.innerText = mFormat + ":" + sFormat;

    if (totalSeg <= 20) {
        elContador.style.color = "#ff3b30";
    } else {
        elContador.style.color = "#ffab00";
    }
}
setInterval(atualizarRelogio, 1000);
atualizarRelogio();
</script>
"""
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

# --- ALERTA SONORO NO NAVEGADOR ---
def tocar_alerta_sonoro():
    som_html = """
    <audio autoplay>
        <source src="https://google.com" type="audio/ogg">
    </audio>
    """
    st.markdown(som_html, unsafe_allow_html=True)

# --- VERIFICAÇÃO DE HORÁRIO (ALERTA OTC) ---
def verificar_mercado_aberto():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    dia_semana = agora.weekday()
    hora = agora.hour
    if dia_semana >= 5 or (hora >= 18 or hora < 8):
        return False, agora
    return True, agora

# --- CÁLCULO DO PRÓXIMO FECHAMENTO DE VELA M5 ---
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

# --- CÁLCULO DE INDICADORES INSTITUCIONAIS ---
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

# --- COLETA PROFUNDA DAS 5 MOEDAS ---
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
            pos_bb = "ROMPENDO TOPO (Sobrecompra Extrema - Alerta Venda)"
        elif u['close'] <= u['BB_LOW']:
            pos_bb = "ROMPENDO FUNDO (Sobrevenda Extrema - Alerta Compra)"
        else:
            pos_bb = "DENTRO DO CANAL (Normal)"

        vol_ratio = round(u['volume'] / u['VOL_MEDIA'], 2) if u['VOL_MEDIA'] > 0 else 1.0
        
        relatorio[nome] = {
            "preco": round(u['close'], casas),
            "variacao": round(variacao_5m, 2),
            "rsi": round(u['RSI'], 1),
            "ema_9": round(u['EMA_9'], casas),
            "ema_21": round(u['EMA_21'], casas),
            "tendencia_ema": "ALTA" if u['EMA_9'] > u['EMA_21'] else "BAIXA",
            "bollinger": pos_bb,
            "macd_status": "ALTA (MACD > Sinal)" if u['MACD'] > u['MACD_SIGNAL'] else "BAIXA (MACD < Sinal)",
            "volume_forca": f"{vol_ratio}x a média"
        }
    return relatorio

# --- COLETA DE NOTÍCIAS ---
def obter_noticias():
    feed = feedparser.parse("https://cointelegraph.com.br")
    manchetes = [entry.title for entry in feed.entries[:6]]
    return "\n- ".join(manchetes) if manchetes else "Sem notícias críticas no momento."

# --- INTELIGÊNCIA ULTRA DE SELEÇÃO ÚNICA ---
def analisar_ultra_ia(dados_moedas, noticias):
    resumo_tecnico = ""
    for nome, d in dados_moedas.items():
        resumo_tecnico += (
            f"\n[{nome}]\n"
            f"- Preço: ${d['preco']} | Variação 5m: {d['variacao']}%\n"
            f"- RSI(14): {d['rsi']} | Tendência EMA: {d['tendencia_ema']}\n"
            f"- Bandas de Bollinger: {d['bollinger']}\n"
            f"- MACD: {d['macd_status']} | Volume: {d['volume_forca']}\n"
        )

    prompt = f"""
    Você é um algoritmo institucional de elite para Opções Binárias M5 (IQ Option).
    A vela atual de 5 minutos está prestes a fechar em 15 segundos.
    Vasculhe BTC, ETH, SOL, XRP e DOGE cruzando RSI, Bandas de Bollinger, MACD, Médias Móveis, Volume e Notícias, e ESCOLHA A MELHOR ENTRADA PARA A PRÓXIMA VELA M5.

    DADOS PROFUNDOS EM TEMPO REAL (M5):
    {resumo_tecnico}

    NOTÍCIAS DO MERCADO:
    - {noticias}

    Regras de Decisão:
    1. Escolha a moeda com maior confluência técnica real para a abertura da próxima vela de 5 minutos.
    2. Só dê CONFIANCA acima de 75% se houver alinhamento claro (ex: RSI extremo + toque na Banda de Bollinger + confirmação de MACD/Volume). Caso contrário, mantenha abaixo de 70% e mande AGUARDAR.

    Responda EXATAMENTE neste formato (sem texto extra):
    MELHOR_MOEDA: [Nome exato da melhor moeda escolhida]
    ACAO: [COMPRA / VENDA / AGUARDAR]
    CONFIANCA: [Apenas número de 0 a 100]%
    GATILHO: [Explicação técnica direta em 2 linhas]
    RANKING_GERAL: [Resumo de 1 linha das outras 4 moedas]
    """
    
    resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    return resposta.text

# --- PAINEL VISUAL DO SITE ---
mercado_aberto, agora_br = verificar_mercado_aberto()
hora_str = agora_br.strftime("%d/%m %H:%M:%S")

if not mercado_aberto:
    st.warning(f"⚠️ **ALERTA OTC ({hora_str}):** Horário provável de OTC na IQ Option. Não opere se estiver escrito *(OTC)*!")
else:
    st.success(f"✅ **MERCADO ABERTO ({hora_str}):** Ativos reais disponíveis na IQ Option (confira se não tem OTC).")

col1, col2 = st.columns([2, 1])
with col1:
    executar_agora = st.button("⚡ TESTAR VARREDURA IMEDIATA AGORA", use_container_width=True)
with col2:
    piloto_m5 = st.toggle("⏱️ Piloto Automático Sincronizado M5 (15s antes)", value=False)

# --- EXECUÇÃO SINCRONIZADA ---
if piloto_m5:
    segundos_espera, hora_vela = segundos_para_gatilho_m5()
    if segundos_espera > 2:
        st.info(f"⏳ **Radar Sincronizado Ativo!** A varredura automática vai disparar **15 segundos antes das {hora_vela}** (faltam **{segundos_espera} segundos**)...")
        barra = st.progress(0)
        for i in range(segundos_espera):
            time.sleep(1)
            progresso = min(100, int(((i + 1) / segundos_espera) * 100))
            barra.progress(progresso)
        st.rerun()

if executar_agora or piloto_m5:
    with st.spinner("⚡ Analisando fechamento da vela M5 nas 5 moedas..."):
        dados = obter_dados_ultra()
        noticias = obter_noticias()
        
        try:
            veredito = analisar_ultra_ia(dados, noticias)
        match_conf = re.search(r"CONFIANCA:\s*(\d+)", veredito)
confianca = int(match_conf.group(1)) if match_conf else 0
is_sinal_forte = ("COMPRA" in veredito or "VENDA" in veredito) and confianca >= 75
st.divider()
st.subheader(f"🎯 Alvo Selecionado ({datetime.now(pytz.timezone('America/Sao_Paulo')).strftime('%H:%M:%S')})")
if is_sinal_forte:
tocar_alerta_sonoro()
st.success(f"🚨 SINAL SNIPER LIBERADO (CONFIANÇA: {confianca}%) — ENTRE NA VIRADA DA VELA!")
st.code(veredito)
st.info("⏱️ AÇÃO IMEDIATA: Abra a moeda indicada na IQ Option e clique assim que o relógio zerar (expiração de 5 minutos).")
else:
st.warning(f"🛡️ PROTEÇÃO DE BANCA — SEM ENTRADA CLARA PARA ESTA VELA (Máx: {confianca}%)")
st.code(veredito)
except Exception as e:
st.error(f"⚠️ Erro na análise: {e}")
st.divider()
st.subheader("📊 Raio-X das 5 Moedas no Fechamento (M5)")
cols = st.columns(5)
for idx, (nome, d) in enumerate(dados.items()):
with cols[idx]:
st.metric(label=nome.split()[0], value=f"${d['preco']}", delta=f"{d['variacao']}%")
st.caption(f"RSI: {d['rsi']} | Vol: {d['volume_forca']}")
if piloto_m5:
time.sleep(22)
st.rerun()

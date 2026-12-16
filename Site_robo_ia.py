import streamlit as st
import ccxt
import pandas as pd
import feedparser
from google import genai
from datetime import datetime
import pytz
import re
import time

# --- CONFIGURAÇÃO DA PÁGINA WEB ---
st.set_page_config(page_title="Ultra Radar Sniper IA — M5", page_icon="⚡", layout="wide")
st.title("⚡ Ultra Radar Sniper IA — IQ Option (M5)")
st.caption("Varredura Profunda: Bitcoin • Ethereum • Solana • Ripple (XRP) • Dogecoin")

GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"].strip()
client = genai.Client(api_key=GEMINI_API_KEY)

MOEDAS = {
    "Bitcoin (BTC/USD)": "BTC/USD",
    "Ethereum (ETH/USD)": "ETH/USD",
    "Solana (SOL/USD)": "SOL/USD",
    "Ripple (XRP/USD)": "XRP/USD",
    "Dogecoin (DOGE/USD)": "DOGE/USD"
}

# --- VERIFICAÇÃO DE HORÁRIO (ALERTA OTC) ---
def verificar_mercado_aberto():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    dia_semana = agora.weekday()
    hora = agora.hour
    if dia_semana >= 5 or (hora >= 18 or hora < 8):
        return False, agora.strftime("%d/%m %H:%M:%S")
    return True, agora.strftime("%d/%m %H:%M:%S")

# --- CÁLCULO DE INDICADORES INSTITUCIONAIS ---
def calcular_indicadores(df):
    # 1. RSI (14)
    delta = df['close'].diff()
    gain = delta.clip(lower=0)
    loss = -1 * delta.clip(upper=0)
    ema_gain = gain.ewm(com=13, adjust=False).mean()
    ema_loss = loss.ewm(com=13, adjust=False).mean()
    rs = ema_gain / ema_loss
    df['RSI'] = 100 - (100 / (1 + rs))

    # 2. Médias Móveis Exponenciais (EMA 9 e 21)
    df['EMA_9'] = df['close'].ewm(span=9, adjust=False).mean()
    df['EMA_21'] = df['close'].ewm(span=21, adjust=False).mean()

    # 3. Bandas de Bollinger (20, 2) - Detecta esticamento extremo
    df['BB_MID'] = df['close'].rolling(window=20).mean()
    df['BB_STD'] = df['close'].rolling(window=20).std()
    df['BB_UP'] = df['BB_MID'] + (df['BB_STD'] * 2)
    df['BB_LOW'] = df['BB_MID'] - (df['BB_STD'] * 2)

    # 4. MACD (12, 26, 9) - Momentum de reversão
    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_SIGNAL'] = df['MACD'].ewm(span=9, adjust=False).mean()

    # 5. Volume Relativo (Compara volume atual com a média das últimas 20 velas)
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
        
        # Posição nas Bandas de Bollinger
        if u['close'] >= u['BB_UP']:
            pos_bb = "ROMPENDO TOPO (Sobrecompra Extrema - Alerta Venda)"
        elif u['close'] <= u['BB_LOW']:
            pos_bb = "ROMPENDO FUNDO (Sobrevenda Extrema - Alerta Compra)"
        else:
            pos_bb = "DENTRO DO CANAL (Normal)"

        # Força do Volume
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
    Sua missão é vasculhar as 5 criptomoedas abaixo (BTC, ETH, SOL, XRP, DOGE), cruzar RSI, Bandas de Bollinger, MACD, Médias Móveis, Volume e Notícias, e ESCOLHER A MELHOR OPORTUNIDADE DO MOMENTO.

    DADOS PROFUNDOS EM TEMPO REAL (M5):
    {resumo_tecnico}

    NOTÍCIAS DO MERCADO:
    - {noticias}

    Regras de Decisão:
    1. Compare todas as 5 moedas e escolha a que tem maior confluência técnica real para a próxima vela de 5 minutos.
    2. Só dê CONFIANCA acima de 75% se houver alinhamento claro (ex: RSI extremo + toque na Banda de Bollinger + confirmação de MACD/Volume). Se o mercado estiver lateralizado/neutro, mantenha a confiança abaixo de 70% e mande AGUARDAR.

    Responda EXATAMENTE neste formato (sem texto extra):
    MELHOR_MOEDA: [Nome exato da melhor moeda escolhida]
    ACAO: [COMPRA / VENDA / AGUARDAR]
    CONFIANCA: [Apenas número de 0 a 100]%
    GATILHO: [Explicação técnica direta em 2 linhas dizendo por que essa foi a escolhida]
    RANKING_GERAL: [Resumo de 1 linha das outras 4 moedas]
    """
    
    resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    return resposta.text

# --- PAINEL VISUAL DO SITE ---
mercado_aberto, hora_atual = verificar_mercado_aberto()

if not mercado_aberto:
    st.warning(f"⚠️ **ALERTA OTC ({hora_atual}):** Horário provável de OTC na IQ Option. Use apenas para acompanhar o radar — **não opere** se estiver escrito *(OTC)*!")
else:
    st.success(f"✅ **MERCADO ABERTO ({hora_atual}):** Ativos reais disponíveis na IQ Option (confira se não tem OTC).")

# Controle de Modo Automático ou Manual
col_btn1, col_btn2 = st.columns([2, 1])
with col_btn1:
    executar_manual = st.button("⚡ CAÇAR MELHOR ENTRADA AGORA (5 MOEDAS)", use_container_width=True, type="primary")
with col_btn2:
    modo_auto = st.toggle("🔄 Radar Automático (60s)", value=False)

if executar_manual or modo_auto:
    with st.spinner("Inteligência Ultra varrendo BTC, ETH, SOL, XRP e DOGE (RSI + Bollinger + MACD + Volume)..."):
        dados = obter_dados_ultra()
        noticias = obter_noticias()
        
        try:
            veredito = analisar_ultra_ia(dados, noticias)
            
            match_conf = re.search(r"CONFIANCA:\s*(\d+)", veredito)
            confianca = int(match_conf.group(1)) if match_conf else 0
            
            is_sinal_forte = ("COMPRA" in veredito or "VENDA" in veredito) and confianca >= 75

            st.divider()
            st.subheader("🎯 Alvo Selecionado pela Inteligência Ultra")

            if is_sinal_forte:
                st.success(f"🚨 **OPORTUNIDADE SNIPER DETECTADA — CONFIANÇA: {confianca}%**")
                st.markdown(f"```\n{veredito}\n```")
                st.info("⏱️ **COMO EXECUTAR NA IQ OPTION:** Abra imediatamente a moeda indicada acima, espere o relógio da vela atual de 5 minutos zerar e clique na abertura da nova vela com expiração para **5 minutos**.")
            else:
                st.warning(f"🛡️ **PROTEÇÃO DE BANCA ATIVA — NENHUMA ENTRADA CLARA AGORA (Máx: {confianca}%)**")
                st.markdown(f"```\n{veredito}\n```")
                st.caption("O algoritmo varreu as 5 moedas e bloqueou entradas fracas. Deixe o Radar Automático ligado para ele avisar assim que surgir um padrão forte.")

        except Exception as e:
            st.error(f"⚠️ Erro na análise: `{e}`")

        st.divider()
        st.subheader("📊 Raio-X Técnico das 5 Moedas (M5)")
        
        cols = st.columns(5)
        for idx, (nome, d) in enumerate(dados.items()):
            with cols[idx]:
                st.metric(label=nome.split()[0], value=f"${d['preco']}", delta=f"{d['variacao']}%")
                st.caption(f"RSI: **{d['rsi']}** | Vol: **{d['volume_forca']}**")
                st.caption(f"MACD: {d['macd_status'].split()[0]}")

        with st.expander("📰 Manchetes e Bollingers detalhados"):
            st.write(noticias)
            st.json(dados)

    # Se o Radar Automático estiver ligado, espera 60 segundos e varre de novo sozinho
    if modo_auto:
        time.sleep(60)
        st.rerun()
    

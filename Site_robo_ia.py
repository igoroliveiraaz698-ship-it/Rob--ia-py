import streamlit as st
import ccxt
import pandas as pd
import feedparser
from google import genai
from datetime import datetime
import pytz
import re

# --- CONFIGURAÇÃO DA PÁGINA WEB ---
st.set_page_config(page_title="Scanner Sniper IA — Multi-Cripto", page_icon="🎯", layout="wide")
st.title("🎯 Scanner Sniper IA — IQ Option (M5)")
st.caption("Varredura simultânea em tempo real: Bitcoin (BTC) • Ethereum (ETH) • Ripple (XRP) • Dogecoin (DOGE)")

# Puxa a chave escondida nos Secrets do Streamlit
GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"].strip()
client = genai.Client(api_key=GEMINI_API_KEY)

MOEDAS = {
    "Bitcoin (BTC/USD)": "BTC/USD",
    "Ethereum (ETH/USD)": "ETH/USD",
    "Ripple (XRP/USD)": "XRP/USD",
    "Dogecoin (DOGE/USD)": "DOGE/USD"
}

# --- DESCOBRE AUTOMATICAMENTE O MODELO ATIVO NA SUA CONTA ---
def obter_modelo_disponivel():
    modelos_ativos = []
    for m in client.models.list():
        nome = m.name.replace("models/", "")
        if "gemini" in nome and "embedding" not in nome and "imagen" not in nome:
            modelos_ativos.append(nome)
    # Dá preferência aos modelos flash por serem mais rápidos
    for nome in modelos_ativos:
        if "flash" in nome:
            return nome
    return modelos_ativos[0] if modelos_ativos else "gemini-2.5-flash"

# --- VERIFICAÇÃO DE HORÁRIO (ALERTA OTC) ---
def verificar_mercado_aberto():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    dia_semana = agora.weekday()
    hora = agora.hour

    if dia_semana >= 5 or (hora >= 18 or hora < 8):
        return False, agora.strftime("%d/%m %H:%M")
    return True, agora.strftime("%d/%m %H:%M")

# --- CÁLCULO PURO DE RSI ---
def calcular_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -1 * delta.clip(upper=0)
    ema_gain = gain.ewm(com=period - 1, adjust=False).mean()
    ema_loss = loss.ewm(com=period - 1, adjust=False).mean()
    rs = ema_gain / ema_loss
    return 100 - (100 / (1 + rs))

# --- COLETA DE DADOS DE TODAS AS MOEDAS ---
def obter_dados_todas_moedas():
    exchange = ccxt.kraken()
    relatorio = {}
    
    for nome, par in MOEDAS.items():
        velas = exchange.fetch_ohlcv(par, timeframe='5m', limit=60)
        df = pd.DataFrame(velas, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        
        df['RSI'] = calcular_rsi(df['close'], 14)
        df['EMA_9'] = df['close'].ewm(span=9, adjust=False).mean()
        df['EMA_21'] = df['close'].ewm(span=21, adjust=False).mean()
        
        ultima = df.iloc[-1]
        anterior = df.iloc[-2]
        variacao_5m = ((ultima['close'] - anterior['close']) / anterior['close']) * 100
        
        casas = 4 if "XRP" in par or "DOGE" in par else 2
        
        relatorio[nome] = {
            "preco": round(ultima['close'], casas),
            "variacao": round(variacao_5m, 2),
            "rsi": round(ultima['RSI'], 1),
            "ema_9": round(ultima['EMA_9'], casas),
            "ema_21": round(ultima['EMA_21'], casas),
            "tendencia_ema": "ALTA (EMA9 > EMA21)" if ultima['EMA_9'] > ultima['EMA_21'] else "BAIXA (EMA9 < EMA21)"
        }
    return relatorio

# --- COLETA DE NOTÍCIAS ---
def obter_noticias():
    feed = feedparser.parse("https://cointelegraph.com.br")
    manchetes = [entry.title for entry in feed.entries[:6]]
    return "\n- ".join(manchetes) if manchetes else "Sem notícias críticas no momento."

# --- ANÁLISE CONJUNTA DE PONTA A PONTA COM IA ---
def analisar_mercado_completo(dados_moedas, noticias):
    resumo_tecnico = ""
    for nome, d in dados_moedas.items():
        resumo_tecnico += (
            f"\nMOEDA: {nome}\n"
            f"- Preço: ${d['preco']} (Variação 5m: {d['variacao']}%)\n"
            f"- RSI (14): {d['rsi']}\n"
            f"- Médias Móveis: {d['tendencia_ema']} (EMA9: {d['ema_9']} | EMA21: {d['ema_21']})\n"
        )

    prompt = f"""
    Você é um analista quantitativo institucional especialista em Opções Binárias (expiração de 5 minutos - M5) para a IQ Option.
    Analise as 4 criptomoedas abaixo cruzando RSI, Médias Móveis, força da vela e notícias recentes.
    Seja rigoroso: só dê sinal de COMPRA ou VENDA se houver forte confluência técnica. Caso contrário, mande AGUARDAR.

    DADOS AO VIVO DAS 4 MOEDAS (M5):
    {resumo_tecnico}

    ÚLTIMAS NOTÍCIAS DO MERCADO CRIPTO:
    - {noticias}

    Responda EXATAMENTE seguindo este bloco para cada uma das 4 moedas, separado por '---':

    MOEDA: [Nome exato da moeda]
    SINAL: [COMPRA / VENDA / AGUARDAR]
    CONFIANCA: [Apenas número de 0 a 100]%
    MOTIVO: [Explicação direta e profissional em 1 frase curta]
    ---
    """
    
    modelo_escolhido = obter_modelo_disponivel()
        resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        )
    )
    return resposta.text

# --- PAINEL VISUAL DO SITE ---
mercado_aberto, hora_atual = verificar_mercado_aberto()

if not mercado_aberto:
    st.warning(f"⚠️ **ALERTA DE HORÁRIO ({hora_atual}):** A IQ Option provavelmente está em **OTC** agora. Não opere se o ativo estiver escrito *(OTC)* na corretora!")
else:
    st.success(f"✅ **MERCADO ABERTO ({hora_atual}):** Confira na IQ Option se o ativo está sem *(OTC)* antes de entrar.")

if st.button("🚀 ESCANEAR BTC, ETH, XRP E DOGE AGORA (M5)", use_container_width=True, type="primary"):
    with st.spinner("Varrendo gráficos M5 e cruzando com Inteligência Artificial..."):
        dados = obter_dados_todas_moedas()
        noticias = obter_noticias()
        
        st.divider()
        st.subheader("📊 Painel de Cotações & Indicadores ao Vivo (M5)")
        
        colunas = st.columns(4)
        for idx, (nome, d) in enumerate(dados.items()):
            with colunas[idx]:
                st.metric(
                    label=nome,
                    value=f"${d['preco']}",
                    delta=f"{d['variacao']}% (5m)"
                )
                st.caption(f"RSI: **{d['rsi']}** | {d['tendencia_ema'].split()[0]}")

        st.divider()
        st.subheader("🧠 Veredito da IA — Melhores Entradas M5")

        try:
            analise_texto = analisar_mercado_completo(dados, noticias)
            blocos = [b.strip() for b in analise_texto.split("---") if b.strip()]
            
            encontrou_boa = False
            for bloco in blocos:
                match_conf = re.search(r"CONFIANCA:\s*(\d+)", bloco)
                confianca = int(match_conf.group(1)) if match_conf else 0
                
                is_entrada = ("COMPRA" in bloco or "VENDA" in bloco) and confianca >= 75
                
                if is_entrada:
                    encontrou_boa = True
                    st.success(f"🔥 **ENTRADA BOA LIBERADA ({confianca}% de Confiança)**\n\n{bloco}")
                else:
                    st.info(f"⏳ **FILTRADO / AGUARDAR ({confianca}% de Confiança)**\n\n{bloco}")

            if encontrou_boa:
                st.warning("⏱️ **Instrução IQ Option:** Entre apenas na moeda com tarjeta **VERDE**, na abertura da próxima vela de 5 minutos, com expiração de **5 minutos**.")

        except Exception as e:
            st.error(f"⚠️ **Erro na análise da IA:**\n\nDetalhe técnico: `{e}`")

        with st.expander("📰 Manchetes analisadas nesta varredura"):
            st.write(noticias)
        

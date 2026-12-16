import streamlit as st
import ccxt
import pandas as pd
import pandas_ta as ta
import feedparser
from google import genai
from datetime import datetime
import pytz
import re

# --- CONFIGURAÇÃO DA PÁGINA WEB ---
st.set_page_config(page_title="Sniper IA - IQ Option M5", page_icon="🎯", layout="wide")
st.title("🎯 Terminal Sniper IA — BTC/USD (Modo IQ Option M5)")

# Cole sua chave do Google AI Studio dentro das aspas abaixo:
GEMINI_API_KEY = "SUA_CHAVE_GEMINI_AQUI"
client = genai.Client(api_key=GEMINI_API_KEY)

# --- VERIFICAÇÃO DE HORÁRIO (ALERTA OTC) ---
def verificar_mercado_aberto():
    fuso_br = pytz.timezone('America/Sao_Paulo')
    agora = datetime.now(fuso_br)
    dia_semana = agora.weekday() # 0 = Segunda, 5 = Sábado, 6 = Domingo
    hora = agora.hour

    # Finais de semana ou madrugada geralmente são OTC na IQ Option
    if dia_semana >= 5 or (hora >= 18 or hora < 8):
        return False, agora.strftime("%d/%m %H:%M")
    return True, agora.strftime("%d/%m %H:%M")

# --- COLETA DE DADOS TÉCNICOS (M5) ---
def obter_dados_mercado():
    exchange = ccxt.binance()
    velas = exchange.fetch_ohlcv('BTC/USDT', timeframe='5m', limit=100)
    df = pd.DataFrame(velas, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    
    # Indicadores Técnicos calibrados para M5
    df['RSI'] = ta.rsi(df['close'], length=14)
    df['EMA_9'] = ta.ema(df['close'], length=9)
    df['EMA_21'] = ta.ema(df['close'], length=21)
    
    ultima = df.iloc[-1]
    anterior = df.iloc[-2]
    
    variacao_5m = ((ultima['close'] - anterior['close']) / anterior['close']) * 100
    
    return {
        "preco_atual": round(ultima['close'], 2),
        "variacao_5m": round(variacao_5m, 2),
        "rsi": round(ultima['RSI'], 2),
        "ema_9": round(ultima['EMA_9'], 2),
        "ema_21": round(ultima['EMA_21'], 2),
        "volume": round(ultima['volume'], 2),
        "historico_df": df
    }

# --- COLETA DE NOTÍCIAS EM TEMPO REAL ---
def obter_noticias():
    feed = feedparser.parse("https://cointelegraph.com.br")
    manchetes = [entry.title for entry in feed.entries[:5]]
    return "\n- ".join(manchetes)

# --- ANÁLISE COM INTELIGÊNCIA ARTIFICIAL ---
def analisar_com_ia(dados, noticias):
    prompt = f"""
    Você é um analista quantitativo especialista em Opções Binárias (expiração de 5 minutos - M5) para o par Bitcoin (BTC/USD).
    Analise os dados técnicos e as notícias abaixo com rigor máximo. Só recomende COMPRA ou VENDA se houver forte confluência. Caso contrário, responda AGUARDAR.

    DADOS TÉCNICOS (VELAS DE 5 MINUTOS):
    - Preço Atual: ${dados['preco_atual']}
    - Variação da última vela M5: {dados['variacao_5m']}%
    - RSI (14): {dados['rsi']} (Abaixo de 30 = Compra forte | Acima de 70 = Venda forte)
    - Média Móvel Rápida (EMA 9): ${dados['ema_9']}
    - Média Móvel Lenta (EMA 21): ${dados['ema_21']}
    - Volume: {dados['volume']}

    NOTÍCIAS RECENTES:
    - {noticias}

    Responda EXATAMENTE neste formato (sem texto extra):
    SINAL: [COMPRA / VENDA / AGUARDAR]
    CONFIANCA: [Apenas o número de 0 a 100]%
    MOTIVO: [Explicação direta em 2 linhas]
    """
    
    resposta = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    return resposta.text

# --- PAINEL VISUAL DO SITE ---
mercado_aberto, hora_atual = verificar_mercado_aberto()

if not mercado_aberto:
    st.warning(f"⚠️ **ALERTA DE HORÁRIO ({hora_atual}):** A IQ Option provavelmente está operando em **OTC** agora. Este robô lê o mercado real — **não opere** se o par na corretora estiver escrito *(OTC)*!")
else:
    st.success(f"✅ **HORÁRIO DE MERCADO ABERTO ({hora_atual}):** Verifique na IQ Option se o ativo **BTC/USD** está sem a sigla *(OTC)* antes de entrar.")

st.divider()

if st.button("🚀 ANALISAR ENTRADA PARA PRÓXIMA VELA (M5)", use_container_width=True):
    with st.spinner("Cruzando gráfico M5 da Binance, RSI, Médias e Notícias..."):
        dados = obter_dados_mercado()
        noticias = obter_noticias()
        parecer = analisar_com_ia(dados, noticias)
        
        # Extrai a porcentagem de confiança da resposta da IA
        match_conf = re.search(r"CONFIANCA:\s*(\d+)", parecer)
        confianca = int(match_conf.group(1)) if match_conf else 0
        
        # Exibe indicadores no topo
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Preço BTC", f"${dados['preco_atual']}", f"{dados['variacao_5m']}%")
        c2.metric("RSI (14)", dados['rsi'])
        c3.metric("EMA 9", f"${dados['ema_9']}")
        c4.metric("EMA 21", f"${dados['ema_21']}")
        
        st.subheader("🎯 Resultado da Varredura")
        
        # Trava de Segurança: Só libera sinal acima de 75%
        if confianca >= 75 and ("COMPRA" in parecer or "VENDA" in parecer):
            st.success(f"🔥 **SINAL LIBERADO (Confiança: {confianca}%)**")
            st.markdown(f"```\n{parecer}\n```")
            st.info("⏱️ **Como entrar na IQ Option:** Aguarde a vela atual de 5 minutos terminar e entre na abertura da próxima vela com tempo de expiração de **5 minutos**.")
        else:
            st.error(f"🛑 **ENTRADA BLOQUEADA PELA TRAVA DE SEGURANÇA (Confiança: {confianca}%)**")
            st.markdown(f"```\n{parecer}\n```")
            st.write("A IA detectou baixa probabilidade ou falta de confluência. Aguarde alguns minutos e clique para analisar novamente.")

        with st.expander("📰 Ver manchetes lidas nesta análise"):
            st.write(noticias)
            

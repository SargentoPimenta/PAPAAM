import requests
import pandas as pd
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

# ==========================================
# 1. FUNCOES DE MATEMATICA AVANCADA
# ==========================================

def calcular_edge(probabilidade, odd):
    prob_decimal = probabilidade / 100
    return ((prob_decimal * odd) - 1) * 100

def calcular_poisson(k, lambd):
    return (math.exp(-lambd) * (lambd ** k)) / math.factorial(k)

def modelo_preditivo_avancado(time_casa, time_fora, df):
    """Calcula Forca de Ataque e Defesa baseada na media da LIGA inteira"""
    
    # 1. Medias da Liga Inteira
    media_liga_gols_casa = df['FTHG'].mean()
    media_liga_gols_fora = df['FTAG'].mean()
    
    # 2. Dados do Time da Casa
    jogos_casa = df[df['HomeTeam'] == time_casa]
    if jogos_casa.empty:
        return {} # Se o time nao estiver no banco de dados, ignora o jogo
        
    media_feitos_casa = jogos_casa['FTHG'].mean()
    media_sofridos_casa = jogos_casa['FTAG'].mean()
    
    # Forca de Ataque = O quanto o time faz a mais que a media da liga
    forca_ataque_casa = media_feitos_casa / media_liga_gols_casa if media_liga_gols_casa > 0 else 1
    forca_defesa_casa = media_sofridos_casa / media_liga_gols_fora if media_liga_gols_fora > 0 else 1

    # 3. Dados do Time de Fora
    jogos_fora = df[df['AwayTeam'] == time_fora]
    if jogos_fora.empty:
        return {}
        
    media_feitos_fora = jogos_fora['FTAG'].mean()
    media_sofridos_fora = jogos_fora['FTHG'].mean()
    
    forca_ataque_fora = media_feitos_fora / media_liga_gols_fora if media_liga_gols_fora > 0 else 1
    forca_defesa_fora = media_sofridos_fora / media_liga_gols_casa if media_liga_gols_casa > 0 else 1

    # 4. Expectativa Real de Gols para a partida especifica
    expectativa_casa = forca_ataque_casa * forca_defesa_fora * media_liga_gols_casa
    expectativa_fora = forca_ataque_fora * forca_defesa_casa * media_liga_gols_fora

    prob_casa, prob_fora, prob_empate, prob_under_25 = 0, 0, 0, 0

    for gols_casa in range(6):
        for gols_fora in range(6):
            prob_placar = calcular_poisson(gols_casa, expectativa_casa) * calcular_poisson(gols_fora, expectativa_fora)
            
            if gols_casa > gols_fora: prob_casa += prob_placar
            elif gols_fora > gols_casa: prob_fora += prob_placar
            else: prob_empate += prob_placar
                
            if (gols_casa + gols_fora) < 2.5: prob_under_25 += prob_placar

    return {
        time_casa: prob_casa * 100,
        time_fora: prob_fora * 100,
        "Draw": prob_empate * 100,
        "Under_2.5": prob_under_25 * 100,
        "Over_2.5": (1 - prob_under_25) * 100
    }

# ==========================================
# 2. MOTOR PRINCIPAL DO BOT
# ==========================================

API_KEY = 'd66de221ec9175d2ecdaac5a156d1856' 
SPORT = 'soccer_brazil_campeonato' 
REGIONS = 'eu' 
MARKETS = 'h2h,totals' 
ODDS_FORMAT = 'decimal' 

print("==================================================")
print("INICIANDO SCANNER MASSIVO DE APOSTAS")
print("==================================================")

# Baixando um banco de dados real da internet (Brasileirao)
print("1. Baixando banco de dados historico...")
url_csv = "https://www.football-data.co.uk/new/BRA.csv"
try:
    df_historico = pd.read_csv(url_csv)
    # Padronizando os nomes das colunas para o nosso padrao
    df_historico.rename(columns={'Home': 'HomeTeam', 'Away': 'AwayTeam', 'HG': 'FTHG', 'AG': 'FTAG'}, inplace=True)
    print(f"-> Base carregada com sucesso! Total de jogos lidos: {len(df_historico)}")
except Exception as e:
    print(f"[ERRO] Falha ao carregar banco de dados: {e}")
    sys.exit()

print("\n2. Buscando odds ao vivo de todos os jogos na API...")
url_api = f'https://api.the-odds-api.com/v4/sports/{SPORT}/odds/?apiKey={API_KEY}&regions={REGIONS}&markets={MARKETS}&oddsFormat={ODDS_FORMAT}'
response = requests.get(url_api)

if response.status_code == 200:
    dados_rodada = response.json()
    total_jogos = len(dados_rodada)
    print(f"-> Foram encontrados {total_jogos} jogos disponiveis para aposta.\n")
    
    todas_apostas_de_valor = []

    # VARRENDO TODOS OS JOGOS DA RODADA
    for jogo in dados_rodada:
        time_casa = jogo['home_team']
        time_fora = jogo['away_team']
        
        # Como casas de apostas as vezes escrevem nomes diferentes, 
        # o bot so analisa se tiver certeza que conhece os times
        probabilidades_bot = modelo_preditivo_avancado(time_casa, time_fora, df_historico)
        
        if not probabilidades_bot:
            print(f"[PULANDO] {time_casa} vs {time_fora} (Times nao encontrados no historico exato)")
            continue
            
        casa_de_aposta = jogo['bookmakers'][0] if len(jogo['bookmakers']) > 0 else None
        if not casa_de_aposta:
            continue
            
        print(f"Analisando: {time_casa} vs {time_fora} ({casa_de_aposta['title']})")
        
        for mercado in casa_de_aposta['markets']:
            tipo_mercado = mercado['key']
            for odd in mercado['outcomes']:
                if tipo_mercado == 'totals' and 'point' in odd:
                    nome_resultado = f"{odd['name']}_{odd['point']}"
                else:
                    nome_resultado = odd['name'] 
                    
                valor_odd = odd['price']
                prob_bot = probabilidades_bot.get(nome_resultado, 0)
                
                if prob_bot > 0:
                    edge = calcular_edge(prob_bot, valor_odd)
                    if edge > 0:
                        todas_apostas_de_valor.append({
                            "jogo": f"{time_casa} x {time_fora}",
                            "mercado": nome_resultado,
                            "odd": valor_odd,
                            "prob": prob_bot,
                            "edge": edge
                        })

    # RELATORIO FINAL DA RODADA
    print("\n==================================================")
    print("                RELATORIO DA RODADA               ")
    print("==================================================")
    
    if len(todas_apostas_de_valor) > 0:
        # Ordena para mostrar as 3 melhores oportunidades do dia
        todas_apostas_de_valor.sort(key=lambda x: x["edge"], reverse=True)
        top_3 = todas_apostas_de_valor[:3]
        
        print(f"Foram encontradas {len(todas_apostas_de_valor)} apostas com valor matematico (+EV).")
        print("As Top 3 melhores oportunidades sao:\n")
        
        for i, aposta in enumerate(top_3):
            print(f"TOP {i+1}: Jogo: {aposta['jogo']}")
            print(f"       Mercado: {aposta['mercado'].upper()} | Odd: {aposta['odd']}")
            print(f"       Edge (Vantagem): +{aposta['edge']:.2f}%\n")
    else:
         print("Nenhuma aposta de valor encontrada nesta rodada.")
    print("==================================================")

else:
    print(f"Falha ao conectar com a API de Odds. Codigo: {response.status_code}")
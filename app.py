import streamlit as st
import plotliy.express as px
import requests
import math
from datetime import datetime


#1CONFIGURACIÓN DE LA PÁGINA

st.set_page_config(page_title="Software de Apuestas", layout="wide")
st.title("⚽ Motor de Análisis Estadístico de Apuestas")
st.sidebar.header("Configuración")

API_KEY = st.sidebar.text_input("Introduce tu API Key de API-Football", type="password")
BASE_URL = "https://v3.football.api-sports.io"

UMBRAL_PROB = st.sidebar.slider("Umbral de Eficacia Mínima (%)", 50.0, 90.0, 72.0)
MAX_PARTIDOS = st.sidebar.number_input("Máximo de partidos a analizar", 1, 10, 5)

if not API_KEY:
    st.warning("Por favor, ingresa tu API Key en la barra lateral para comenzar.")

def headers():
    return {"x-apisports-key": API_KEY}

def poisson_prob(promedio, k):
  if promedio <= 0: return 0.0
  return (promedio ** k) * math.exp(-promedio) / math.factorial(k)

def prob_over(promedio, linea):
  limite = math.floor(linea)
  acum_bajo = sum(poisson_prob(promedio, k) for k in range(0, limite + 1))
  return max(0.0, min(1.0, 1.0 - acum_bajo)) * 100

def obtener_urgencia_tabla(league_id, season, team_id):
 url = f"{BASE_URL}/standings?league={league_id}&season={season}"
 resp = requests.get(url, headers=headers(), timeout=15)
 if resp.status_code != 200: return 1.0, "Sin datos"
 data = resp.json().get("response", [])
 if not data: return 1.0, "Sin tabla"
 grupos = data[0].get("league", {}).get("standings", [])
 for grupo in grupos:
  total_equipos = len(grupo)
  for fila in grupo:
   if fila.get("team", {}).get("id") == team_id:
    pos = fila.get("rank", total_equipos // 2)
    pts = fila.get("points", 0)
    jugados = fila.get("all", {}).get("played", 1)
    prom_pts = pts / max(1, jugados)
    if pos <= 4 or pos >= max(1, total_equipos - 3):
     return 1.15, f"Pos #{pos} ({pts} pts) - Alta urgencia"
    elif prom_pts < 1.1:
      return 1.10, f"Pos #{pos} ({pts} pts) - Presión por sumar"
    else:
       return 1.0, f"Pos #{pos} ({pts} pts) - Ritmo normal"
       return 1.0, "No encontrado"

def obtener_ultimos_5(team_id, season):
 url = f"{BASE_URL}/fixtures?team={team_id}&season={season}&status=FT&last=5"
 resp = requests.get(url, headers=headers(), timeout=15)
 if resp.status_code != 200: return [1]*5, [1]*5
 gf, gc = [], []
 for f in resp.json().get("response", []):
  es_local = f["teams"]["home"]["id"] == team_id
  gh = f["goals"]["home"] or 0
  ga = f["goals"]["away"] or 0
  gf.append(gh if es_local else ga)
  gc.append(ga if es_local else gh)
 return (gf if gf else [1]*5), (gc if gc else [1]*5)

def obtener_h2h(local_id, vis_id):
 url = f"{BASE_URL}/fixtures/headtohead?h2h={local_id}-{vis_id}&last=5"
 resp = requests.get(url, headers=headers(), timeout=15)
 if resp.status_code != 200: return {"v_loc": 1, "emp": 2, "v_vis": 1, "prom_goles": 2.4}
 juegos = resp.json().get("response", [])
 if not juegos: return {"v_loc": 1, "emp": 2, "v_vis": 1, "prom_goles": 2.4}
 v_loc = emp = v_vis = goles_totales = 0
 for j in juegos:
  gh = j["goals"]["home"] or 0
  ga = j["goals"]["away"] or 0
  goles_totales += gh + ga
  if gh > ga:
    if j["teams"]["home"]["id"] == local_id: v_loc += 1
    
  elif ga > gh:
   if j["teams"]["away"]["id"] == vis_id: v_vis += 1
   else: v_loc += 1
   return {"v_loc": v_loc, "emp": emp, "v_vis": v_vis, "prom_goles": goles_totales / len(juegos)}

def tiene_alineacion_confirmada(fixture_id):
 url = f"{BASE_URL}/fixtures/lineups?fixture={fixture_id}"
 resp = requests.get(url, headers=headers(), timeout=15)
 if resp.status_code != 200: return False, []
 lineups = resp.json().get("response", [])
 if len(lineups) >= 2 and all(len(eq.get("startXI", [])) >= 10 for eq in lineups[:2]):
  return True, lineups[:2]  
 return False, []

def buscar_partidos_listos(fecha_str):
 url = f"{BASE_URL}/fixtures?date={fecha_str}&status=NS"
 resp = requests.get(url, headers=headers(), timeout=15)
 if resp.status_code != 200: return []
 partidos = resp.json().get("response", [])
 seleccionados = []
 for p in partidos:
   fid = p["fixture"]["id"]
   ok_lineup, lineups = tiene_alineacion_confirmada(fid)
   if ok_lineup:
    seleccionados.append({
    "fixture_id": fid, "liga": p["league"]["name"], "liga_id": p["league"]["id"],
    "temporada": p["league"]["season"], "hora_utc": p["fixture"]["date"],
    "local_id": p["teams"]["home"]["id"], "local": p["teams"]["home"]["name"],
    "vis_id": p["teams"]["away"]["id"], "visitante": p["teams"]["away"]["name"],
    "lineups": lineups
    })
    if len(seleccionados) >= MAX_PARTIDOS: break
    return seleccionados


#INTERFAZ Y EJECUCIÓN

fecha_analisis = st.date_input("Selecciona la fecha de los partidos", datetime.now()).strftime("%Y-%m-%d")

if st.button("Buscar y Analizar Partidos Confirmados") and API_KEY:
  with st.spinner("Conectando a la API y analizando alineaciones..."):
   listos = buscar_partidos_listos(fecha_analisis)
   if not listos:
    st.info("No hay partidos con alineaciones confirmadas para hoy todavía.")
   else:
    for p in listos:
     gf_loc, gc_loc = obtener_ultimos_5(p["local_id"], p["temporada"])
     gf_vis, gc_vis = obtener_ultimos_5(p["vis_id"], p["temporada"])
     h2h = obtener_h2h(p["local_id"], p["vis_id"])

     urg_loc, nota_loc = obtener_urgencia_tabla(p["liga_id"], p["temporada"], p["local_id"])
     urg_vis, nota_vis = obtener_urgencia_tabla(p["liga_id"], p["temporada"], p["vis_id"])

     exp_loc = ((sum(gf_loc)/5 + sum(gc_vis)/5) / 2) * urg_loc
     exp_vis = ((sum(gf_vis)/5 + sum(gc_loc)/5) / 2) * urg_vis

     goles_esp = (exp_loc + exp_vis) * 0.75 + h2h["prom_goles"] * 0.25
     corners_esp = max(7.5, goles_esp * 3.65)
     tarjetas_esp = 4.3 * ((urg_loc + urg_vis)/2)
     tarjetas_1t_esp = tarjetas_esp * 0.46

     f_loc = exp_loc * 1.12 + h2h["v_loc"] * 0.15
     f_vis = exp_vis * 1.00 + h2h["v_vis"] * 0.15
     f_emp = 0.65
     tot = f_loc + f_vis + f_emp
     p_loc, p_emp, p_vis = (f_loc/tot)*100, (f_emp/tot)*100, (f_vis/tot)*100

     consistencia_o15 = (sum(1 for x, y in zip(gf_loc, gc_loc) if (x+y) >= 2) / 5) * 100
     prob_o15 = (prob_over(goles_esp, 1.5) * 0.7) + (consistencia_o15 * 0.3)

     candidatos = [
     ("Más de 1.5 goles", prob_o15),
     ("Más de 8.5 córners (est.)", prob_over(corners_esp, 8.5)),
     ("Más de 3.5 tarjetas (est.)", prob_over(tarjetas_esp, 3.5)),
     ("Más de 1.5 tarjetas 1er tiempo (est.)", prob_over(tarjetas_1t_esp, 1.5)),
     (f"Gana {p['local']} o Empate (1X)", p_loc + p_emp),
     (f"Gana {p['visitante']} o Empate (X2)", p_vis + p_emp)
     ]
     mercados = [m[0]for m in picks_altos]   
     valores = [m[1] for m in picks_altos]
     fig = px.var(mercados,valores)
     st.plotly_chart(fig)
     picks_altos = [m for m in candidatos if m[1] >= UMBRAL_PROB]
     picks_altos.sort(key=lambda x: x[1], reverse=True)

     with st.expander(f"{p['liga']} | {p['local']} vs {p['visitante']}", expanded=True):
      col1, col2 = st.columns(2)
      col1.write(f"Contexto Local: {nota_loc}")
      col2.write(f"Contexto Visitante: {nota_vis}")
      st.write(f"Tendencia 1X2: Local: {p_loc:.1f}% | Empate: {p_emp:.1f}% | Visitante: {p_vis:.1f}%")

     if picks_altos:
      st.success("🎯 Mercados que superan el filtro de eficacia:")
      for nom, prob in picks_altos:
       st.metric(label=nom, value=f"{prob:.1f}%")
     else:
      st.info("Ningún mercado superó el umbral estricto configurado.")

# %%
import pandas as pd
#Importa Dataset %%

df = pd.read_csv("dataset_elpino.csv",sep=";", encoding= 'utf8', on_bad_lines='warn')
# %%
import pandas as pd
import numpy as np
import re

# ---------- 1) Cargar ----------
df_elpino = pd.read_csv("dataset_elpino.csv", sep=";", encoding="utf8", on_bad_lines="warn", low_memory=False)
df_precios = pd.read_excel("IR-GRD V3.1 CON PRECIOS FONASA 2016.xlsx", sheet_name="IR-GRD v3.1")

COL_COD_PREC = "IR-GRD CÓDIGO"
COL_TIPO_PREC = "TIPO GRD"
COL_PRECIO    = "Precio FONASA 2016"

# ---------- 2) Detectar columna GRD en El Pino ----------
def pick_col(cols, candidates):
    low = {c.lower(): c for c in cols}
    for cand in candidates:
        if cand in low:
            return low[cand]
    for c in cols:  # subcadena
        if any(x in c.lower() for x in candidates):
            return c
    return None

col_grd_elpino = pick_col(df_elpino.columns, ["grd", "código grd", "codigo grd", "cod_grd"])
assert col_grd_elpino is not None, f"No encontré columna GRD en El Pino. Columnas: {df_elpino.columns.tolist()}"

# ---------- 3) Parsear GRD del El Pino -> código (5-6 dígitos) y tipo (PH/MH/...) ----------
def parse_grd_text(txt):
    if pd.isna(txt):
        return pd.Series({"grd_code_raw": np.nan, "grd_tipo": np.nan})
    s = str(txt).upper().strip()
    m_code = re.search(r"\b(\d{5,6})\b", s)       # primer 5-6 dígitos
    m_tipo = re.search(r"\b(PH|MH|QH|CH|SH|TH|EH|RH|WH|YH|ZH)\b", s)
    return pd.Series({
        "grd_code_raw": m_code.group(1) if m_code else np.nan,
        "grd_tipo": m_tipo.group(1) if m_tipo else np.nan
    })

tmp = df_elpino[col_grd_elpino].apply(parse_grd_text)
df_elpino = pd.concat([df_elpino, tmp], axis=1)

def norm_code_str(x):
    if pd.isna(x): return np.nan
    s = re.sub(r"[^\d]", "", str(x).strip())
    s = s.lstrip("0") or "0"
    return s

df_elpino["GRD_CODE_STR"] = df_elpino["grd_code_raw"].apply(norm_code_str)
df_elpino["GRD_CODE_INT"] = pd.to_numeric(df_elpino["GRD_CODE_STR"], errors="coerce").astype("Int64")

# ---------- 4) Normalizar código y tipo en precios ----------
def to_str_from_any(x):
    if pd.isna(x): return np.nan
    if isinstance(x, (int, np.integer)): return str(int(x))
    if isinstance(x, float): return str(int(round(x)))
    s = str(x).strip()
    if re.match(r"^\d+(\.0+)?$", s):  # "11011.0"
        return s.split(".", 1)[0]
    return re.sub(r"[^\d]", "", s)

df_precios["PREC_CODE_STR"] = df_precios[COL_COD_PREC].apply(to_str_from_any).apply(norm_code_str)
df_precios["PREC_CODE_INT"] = pd.to_numeric(df_precios["PREC_CODE_STR"], errors="coerce").astype("Int64")
df_precios["PREC_TIPO"] = df_precios[COL_TIPO_PREC].astype(str).str.upper().str.strip()

precios_dedup = (
    df_precios
      .dropna(subset=["PREC_CODE_STR"])
      .drop_duplicates(subset=["PREC_CODE_STR","PREC_TIPO"], keep="first")
      [["PREC_CODE_STR","PREC_CODE_INT","PREC_TIPO", COL_PRECIO]]
      .rename(columns={COL_PRECIO: "precio_fonasa_2016"})
)

n_total = len(df_elpino)

# ---------- 5) Unión A: por código ----------
mA = df_elpino.merge(
    precios_dedup[["PREC_CODE_STR","precio_fonasa_2016"]].drop_duplicates("PREC_CODE_STR"),
    left_on="GRD_CODE_STR", right_on="PREC_CODE_STR", how="left"
).drop(columns=["PREC_CODE_STR"])

hitA = mA["precio_fonasa_2016"].notna().sum()
print(f"[A] match por código: {hitA}/{n_total} = {hitA/n_total:.1%}")

# ---------- 6) Unión B: por (tipo, código) ----------
mB = df_elpino.merge(
    precios_dedup[["PREC_TIPO","PREC_CODE_STR","precio_fonasa_2016"]]
        .drop_duplicates(["PREC_TIPO","PREC_CODE_STR"]),
    left_on=["grd_tipo","GRD_CODE_STR"], right_on=["PREC_TIPO","PREC_CODE_STR"], how="left"
).drop(columns=["PREC_TIPO","PREC_CODE_STR"])

hitB = mB["precio_fonasa_2016"].notna().sum()
print(f"[B] match por (tipo, código): {hitB}/{n_total} = {hitB/n_total:.1%}")

# ---------- 7) Elegir mejor y guardar ----------
best = ("A", mA, hitA) if hitA >= hitB else ("B", mB, hitB)
print(f"➡ Mejor unión: {best[0]}")

df_unido = best[1].copy()
df_unido.to_excel("dataset_unificado_con_precios.xlsx", index=False)
df_unido.to_csv("dataset_unificado_con_precios.csv", index=False, sep=";", encoding="utf-8")
print("✅ Guardado: dataset_unificado_con_precios.xlsx / .csv")

# Muestra ejemplos sin match para ajustar reglas si hace falta
no_match = df_unido[df_unido["precio_fonasa_2016"].isna()]
print("\nEjemplos sin match:")
print(no_match[[col_grd_elpino, "grd_code_raw", "GRD_CODE_STR", "grd_tipo"]].head(10))

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# 1. Cargar dataset
df = pd.read_excel("dataset_unificado_con_precios.xlsx")

# 2. Ver columnas para confirmar qué vamos a graficar
print("Columnas:", df.columns.tolist())

# 3. Distribución de precios
plt.figure(figsize=(10,5))
sns.histplot(df["precio_fonasa_2016"], bins=30, kde=True)
plt.title("Distribución de Precios FONASA 2016")
plt.xlabel("Precio")
plt.ylabel("Frecuencia")
plt.show()

# 4. Top 10 GRD más frecuentes
top_grd = df["GRD"].value_counts().head(10)
plt.figure(figsize=(10,5))
sns.barplot(x=top_grd.values, y=top_grd.index, palette="viridis")
plt.title("Top 10 GRD más frecuentes")
plt.xlabel("Cantidad de casos")
plt.ylabel("GRD")
plt.show()

# 5. Boxplot de precios por sexo
if "Sexo (Desc)" in df.columns:
    plt.figure(figsize=(8,5))
    sns.boxplot(x="Sexo (Desc)", y="precio_fonasa_2016", data=df)
    plt.title("Distribución de precios por sexo")
    plt.show()
# %%

##Rangos Etarios %% %%

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# Cargar dataset
df = pd.read_excel("dataset_unificado_con_precios.xlsx")

# Crear rangos de edad
bins = [0, 14, 29, 44, 59, 74, 120]
labels = ["0-14", "15-29", "30-44", "45-59", "60-74", "75+"]
df["rango_etario"] = pd.cut(df["Edad en años"], bins=bins, labels=labels, right=True)

# Conteo por rango etario
plt.figure(figsize=(8, 5))
sns.countplot(x="rango_etario", data=df, palette="viridis")
plt.title("Distribución por Rango Etario")
plt.show()
# %%
 ##Visualización por sexo
plt.figure(figsize=(8, 5))
sns.countplot(x="rango_etario", hue="Sexo (Desc)", data=df, palette="viridis")
plt.title("Distribución por Rango Etario y Sexo")
plt.show()


# %%
##Clasificar tipos de procedimientos en grupos más grandes
def clasificar_procedimiento(texto):
    if pd.isna(texto):
        return "Sin Procedimiento"
    texto = texto.lower()
    if "cirugía" in texto or "quirúrgico" in texto:
        return "Quirúrgico"
    elif "imagen" in texto or "radiografía" in texto or "tomografía" in texto:
        return "Imagenología"
    elif "laboratorio" in texto or "examen" in texto:
        return "Laboratorio"
    elif "consulta" in texto:
        return "Consulta Médica"
    else:
        return "Otros"

df["Procedimiento_Grupo"] = df["Proced 01 Principal (cod+des)"].apply(clasificar_procedimiento)

# Visualizar la cantidad por grupo
plt.figure(figsize=(8, 5))
sns.countplot(y="Procedimiento_Grupo", data=df, order=df["Procedimiento_Grupo"].value_counts().index, palette="viridis")
plt.title("Cantidad por Grupo de Procedimiento")
plt.show()
# %%

# Costo promedio por rango etario
costo_etario = df.groupby("rango_etario")["precio_fonasa_2016"].mean().reset_index()

plt.figure(figsize=(8,5))
sns.barplot(x="rango_etario", y="precio_fonasa_2016", data=costo_etario, palette="viridis")
plt.title("Costo Promedio por Rango Etario")
plt.ylabel("Costo promedio (FONASA 2016)")
plt.xlabel("Rango etario")
plt.show()
# %%
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

# Ejemplo: Agrupar por rango etario y calcular promedio
costo_etario = df.groupby("rango_etario", as_index=False)["precio_fonasa_2016"].mean()

# Redondear a entero para evitar decimales
costo_etario["precio_promedio"] = costo_etario["precio_fonasa_2016"].round(0).astype(int)

# Gráfico
plt.figure(figsize=(8,5))
ax = sns.barplot(x="rango_etario", y="precio_promedio", data=costo_etario, palette="viridis")

# Agregar etiquetas con el valor completo sobre las barras
for i, row in costo_etario.iterrows():
    ax.text(i, row["precio_promedio"] + (row["precio_promedio"] * 0.02), 
            f"${row['precio_promedio']:,}".replace(",", "."),
            ha='center', va='bottom', fontsize=10, fontweight='bold')

plt.title("Costo Promedio por Rango Etario")
plt.ylabel("Costo Promedio (CLP - 2016)")
plt.xlabel("Rango Etario")
plt.show()

# %%

# ================== ESTÁNDAR DE FORMATO PARA TUS GRÁFICOS ==================
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

sns.set_theme(style="whitegrid")  # mismo look & feel

# Helper: formatea pesos como $972.704 (separador de miles con .)
def pesos_txt(x: float) -> str:
    return f"${x:,.0f}".replace(",", ".")

# Helper: aplica formateo de pesos al eje Y
def formatear_eje_y_en_pesos(ax):
    ax.yaxis.set_major_formatter(mtick.StrMethodFormatter('${x:,.0f}'))
    # cambiar comas por puntos en los ticks
    ticks = [t.get_text() for t in ax.get_yticklabels()]
    ax.set_yticklabels([t.replace(",", ".") for t in ticks])

# Helper: escribe etiquetas arriba de cada barra (en pesos completos)
def anotar_barras(ax, y_offset_pct=0.02):
    for p in ax.patches:
        y = p.get_height()
        if pd.isna(y): 
            continue
        x = p.get_x() + p.get_width()/2
        ax.text(x, y*(1 + y_offset_pct), pesos_txt(y),
                ha='center', va='bottom', fontsize=10, fontweight='bold')

# ================== 1) Costo PROMEDIO por RANGO ETARIO ==================
# Asegura la columna 'rango_etario' (ajusta si ya la tienes creada)
if "rango_etario" not in df.columns and "Edad en años" in df.columns:
    bins   = [0, 14, 29, 44, 59, 74, 120]
    labels = ["0-14", "15-29", "30-44", "45-59", "60-74", "75+"]
    df["rango_etario"] = pd.cut(df["Edad en años"], bins=bins, labels=labels, right=True)

costo_etario = (df.groupby("rango_etario", dropna=False)["precio_fonasa_2016"]
                  .mean().reset_index())

plt.figure(figsize=(9,5))
ax = sns.barplot(data=costo_etario, x="rango_etario", y="precio_fonasa_2016", palette="viridis")
anotar_barras(ax, y_offset_pct=0.02)
formatear_eje_y_en_pesos(ax)
ax.set_title("Costo Promedio por Rango Etario")
ax.set_xlabel("Rango Etario")
ax.set_ylabel("Costo Promedio (CLP - 2016)")
plt.tight_layout()
plt.show()

# ================== 2) Costo PROMEDIO por SEXO ==================
if "Sexo (Desc)" in df.columns:
    costo_sexo = (df.groupby("Sexo (Desc)")["precio_fonasa_2016"].mean().reset_index())
    plt.figure(figsize=(7,5))
    ax = sns.barplot(data=costo_sexo, x="Sexo (Desc)", y="precio_fonasa_2016", palette="viridis")
    anotar_barras(ax, y_offset_pct=0.02)
    formatear_eje_y_en_pesos(ax)
    ax.set_title("Costo Promedio por Sexo")
    ax.set_xlabel("Sexo")
    ax.set_ylabel("Costo Promedio (CLP - 2016)")
    plt.tight_layout()
    plt.show()

# ================== 3) Costo TOTAL por Grupo de Procedimiento ==================
# Crea grupo si no existe (puedes cambiar reglas)
if "Procedimiento_Grupo" not in df.columns and "Proced 01 Principal (cod+des)" in df.columns:
    def clasif_proc(s):
        if pd.isna(s): return "Sin Procedimiento"
        t = str(s).lower()
        if any(k in t for k in ["cirug", "quirur"]): return "Quirúrgico"
        if any(k in t for k in ["imagen", "rx", "radiograf", "tac", "tomograf", "rm"]): return "Imagenología"
        if any(k in t for k in ["lab", "examen", "biops"]): return "Laboratorio"
        if "consulta" in t: return "Consulta"
        return "Otros"
    df["Procedimiento_Grupo"] = df["Proced 01 Principal (cod+des)"].apply(clasif_proc)

if "Procedimiento_Grupo" in df.columns:
    costo_proc = (df.groupby("Procedimiento_Grupo")["precio_fonasa_2016"].sum().reset_index()
                    .sort_values("precio_fonasa_2016", ascending=False))
    plt.figure(figsize=(10,6))
    ax = sns.barplot(data=costo_proc, y="Procedimiento_Grupo", x="precio_fonasa_2016", palette="viridis")
    # anotar al final de la barra (horizontal)
    for p in ax.patches:
        w = p.get_width()
        y = p.get_y() + p.get_height()/2
        ax.text(w*1.01, y, pesos_txt(w), va='center', fontsize=10, fontweight='bold')
    formatear_eje_y_en_pesos(ax)
    ax.set_title("Costo TOTAL por Grupo de Procedimiento")
    ax.set_xlabel("Costo Total (CLP - 2016)")
    ax.set_ylabel("Grupo de Procedimiento")
    plt.tight_layout()
    plt.show()

# ================== 4) TOP-N GRD por COSTO (Promedio y Total) ==================
grd_col = "GRD" if "GRD" in df.columns else ("GRD_CODE_STR" if "GRD_CODE_STR" in df.columns else None)
if grd_col:
    N = 15  # cambia si quieres otro top
    top_prom = (df.groupby(grd_col)["precio_fonasa_2016"].mean()
                  .sort_values(ascending=False).head(N))
    top_total = (df.groupby(grd_col)["precio_fonasa_2016"].sum()
                   .sort_values(ascending=False).head(N))

    # Promedio
    plt.figure(figsize=(11,6))
    ax = sns.barplot(x=top_prom.values, y=top_prom.index, orient="h", palette="viridis")
    for i, v in enumerate(top_prom.values):
        ax.text(v*1.01, i, pesos_txt(v), va='center', fontsize=10, fontweight='bold')
    formatear_eje_y_en_pesos(ax)
    ax.set_title(f"Top {N} GRD por Costo PROMEDIO")
    ax.set_xlabel("Costo Promedio (CLP - 2016)")
    ax.set_ylabel("GRD")
    plt.tight_layout()
    plt.show()

    # Total
    plt.figure(figsize=(11,6))
    ax = sns.barplot(x=top_total.values, y=top_total.index, orient="h", palette="viridis")
    for i, v in enumerate(top_total.values):
        ax.text(v*1.01, i, pesos_txt(v), va='center', fontsize=10, fontweight='bold')
    formatear_eje_y_en_pesos(ax)
    ax.set_title(f"Top {N} GRD por Costo TOTAL")
    ax.set_xlabel("Costo Total (CLP - 2016)")
    ax.set_ylabel("GRD")
    plt.tight_layout()
    plt.show()
# %%
##clasificar procedimientos
def clasificar_procedimiento(desc):
    if pd.isna(desc):
        return "Sin procedimiento"
    desc = desc.lower()
    if any(k in desc for k in ["cirug", "quirur", "laparosc", "artroscop"]):
        return "Quirúrgico"
    if any(k in desc for k in ["rx", "radiograf", "ecograf", "tac", "tomograf", "resonancia"]):
        return "Imagenología"
    if any(k in desc for k in ["lab", "hemograma", "biops", "examen de sangre"]):
        return "Laboratorio"
    if any(k in desc for k in ["consulta", "evaluación", "control"]):
        return "Consulta"
    if any(k in desc for k in ["quimioterapia", "radioterapia", "hemodial", "fisioter"]):
        return "Terapia no quirúrgica"
    return "Otros"

df["Procedimiento_Grupo"] = df["Proced 01 Principal (cod+des)"].apply(clasificar_procedimiento)
# %%
import seaborn as sns
import matplotlib.pyplot as plt

# Función para formatear texto en CLP completo
def format_clp(value):
    return f"${value:,.0f}".replace(",", ".")

# --- 1. Costo promedio por grupo ---
costo_grupo = df.groupby("Procedimiento_Grupo", as_index=False)["precio_fonasa_2016"].mean()

plt.figure(figsize=(8,5))
ax = sns.barplot(x="Procedimiento_Grupo", y="precio_fonasa_2016", data=costo_grupo, palette="viridis")
for i, row in costo_grupo.iterrows():
    ax.text(i, row["precio_fonasa_2016"] + (row["precio_fonasa_2016"]*0.02), 
            format_clp(row["precio_fonasa_2016"]), 
            ha='center', va='bottom', fontsize=10, fontweight='bold')
plt.title("Costo Promedio por Grupo de Procedimiento")
plt.ylabel("Costo Promedio (CLP - 2016)")
plt.xlabel("Grupo de Procedimiento")
plt.xticks(rotation=20)
plt.show()

# --- 2. Costo total por grupo ---
costo_total_grupo = df.groupby("Procedimiento_Grupo", as_index=False)["precio_fonasa_2016"].sum()

plt.figure(figsize=(8,5))
ax = sns.barplot(x="Procedimiento_Grupo", y="precio_fonasa_2016", data=costo_total_grupo, palette="mako")
for i, row in costo_total_grupo.iterrows():
    ax.text(i, row["precio_fonasa_2016"] + (row["precio_fonasa_2016"]*0.02), 
            format_clp(row["precio_fonasa_2016"]), 
            ha='center', va='bottom', fontsize=10, fontweight='bold')
plt.title("Costo Total por Grupo de Procedimiento")
plt.ylabel("Costo Total (CLP - 2016)")
plt.xlabel("Grupo de Procedimiento")
plt.xticks(rotation=20)
plt.show()

# %%

# --- Costo promedio por grupo y sexo ---
costo_grupo_sexo = df.groupby(["Procedimiento_Grupo", "Sexo (Desc)"], as_index=False)["precio_fonasa_2016"].mean()

plt.figure(figsize=(10,6))
ax = sns.barplot(x="Procedimiento_Grupo", y="precio_fonasa_2016", hue="Sexo (Desc)", 
                 data=costo_grupo_sexo, palette="viridis")
for i, row in costo_grupo_sexo.iterrows():
    ax.text(i % len(costo_grupo_sexo["Procedimiento_Grupo"].unique()), 
            row["precio_fonasa_2016"] + (row["precio_fonasa_2016"]*0.02), 
            f"${row['precio_fonasa_2016']:,.0f}".replace(",", "."), 
            ha='center', va='bottom', fontsize=8, fontweight='bold')

plt.title("Costo Promedio por Grupo de Procedimiento y Sexo")
plt.ylabel("Costo Promedio (CLP - 2016)")
plt.xlabel("Grupo de Procedimiento")
plt.xticks(rotation=20)
plt.legend(title="Sexo")
plt.show()
# %%

# --- Costo promedio por grupo y rango etario ---
costo_grupo_edad = df.groupby(["Procedimiento_Grupo", "rango_etario"], as_index=False)["precio_fonasa_2016"].mean()

plt.figure(figsize=(12,6))
ax = sns.barplot(x="Procedimiento_Grupo", y="precio_fonasa_2016", hue="rango_etario", 
                 data=costo_grupo_edad, palette="mako")
for i, row in costo_grupo_edad.iterrows():
    ax.text(i % len(costo_grupo_edad["Procedimiento_Grupo"].unique()), 
            row["precio_fonasa_2016"] + (row["precio_fonasa_2016"]*0.02), 
            f"${row['precio_fonasa_2016']:,.0f}".replace(",", "."), 
            ha='center', va='bottom', fontsize=8, fontweight='bold')

plt.title("Costo Promedio por Grupo de Procedimiento y Rango Etario")
plt.ylabel("Costo Promedio (CLP - 2016)")
plt.xlabel("Grupo de Procedimiento")
plt.xticks(rotation=20)
plt.legend(title="Rango Etario")
plt.show()
# %%

# --- Ranking GRD por costo promedio en cada grupo ---
top_grd_por_grupo = (
    df.groupby(["Procedimiento_Grupo", "GRD"], as_index=False)["precio_fonasa_2016"]
    .mean()
    .sort_values(["Procedimiento_Grupo", "precio_fonasa_2016"], ascending=[True, False])
)

# Mostrar solo el top 5 por grupo
top5 = top_grd_por_grupo.groupby("Procedimiento_Grupo").head(5)

plt.figure(figsize=(12,6))
ax = sns.barplot(x="Procedimiento_Grupo", y="precio_fonasa_2016", hue="GRD", 
                 data=top5, palette="tab10")
plt.title("Top 5 GRD Más Costosos por Grupo de Procedimiento")
plt.ylabel("Costo Promedio (CLP - 2016)")
plt.xlabel("Grupo de Procedimiento")
plt.xticks(rotation=20)
plt.legend(title="GRD")
plt.show()
# %%

# -*- coding: utf-8 -*-
# Runner compacto: MLP (scikit-learn) para predecir precio_fonasa_2016

import re
import numpy as np
import pandas as pd

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

RANDOM_STATE = 42

# 1) Cargar datos
df = pd.read_excel("dataset_unificado_con_precios.xlsx")

# 2) Derivar campos mínimos desde lo que ya tienes
COL_EDAD = "Edad en años"
COL_SEXO = "Sexo (Desc)"
COL_GRD  = "GRD"
COL_DIAG = "Diag 01 Principal (cod+des)"
COL_PROC = "Proced 01 Principal (cod+des)"
TARGET   = "precio_fonasa_2016"

def extract_icd10(code_text):
    if pd.isna(code_text): return np.nan
    s = str(code_text).upper().strip()
    m = re.search(r"\b([A-Z]\d{2}(?:\.\d{1,2})?)\b", s)  # J18.9
    if m: return m.group(1)
    m2 = re.search(r"\b([A-Z]\d{3})\b", s)               # J189
    return m2.group(1) if m2 else np.nan

def icd10_cat3(code):
    if not isinstance(code, str): return np.nan
    m = re.match(r"^[A-Z]\d{2}", code)
    return m.group(0) if m else np.nan

def parse_grd_tipo(txt):
    if pd.isna(txt): return np.nan
    s = str(txt).upper()
    m = re.search(r"\b(PH|MH|QH|CH|SH|TH|EH|RH|WH|YH|ZH)\b", s)
    return m.group(1) if m else np.nan

def extract_proc_code(txt):
    if pd.isna(txt): return np.nan
    s = str(txt).upper()
    m = re.search(r"\b([A-Z]{1,2}\d{2,4})\b", s)  # ajusta si tienes un estándar local
    return m.group(1) if m else np.nan

df["cie10_principal"] = df[COL_DIAG].apply(extract_icd10)
df["cie10_cat3"]      = df["cie10_principal"].apply(icd10_cat3)
df["grd_tipo"]        = df[COL_GRD].apply(parse_grd_tipo)
df["proc_code"]       = df[COL_PROC].apply(extract_proc_code)

# 3) Selección de features (todas disponibles temprano en tu dataset)
features = [COL_EDAD, COL_SEXO, COL_GRD, "grd_tipo", "cie10_cat3", "proc_code"]
features = [c for c in features if c in df.columns]
df = df[df[TARGET].notna()].copy()

X = df[features]
y = df[TARGET].astype(float)

# 4) Split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, shuffle=False
)

# 5) Preprocesamiento
num_cols = [COL_EDAD] if COL_EDAD in X.columns else []
cat_cols = [c for c in features if c not in num_cols]

pre = ColumnTransformer(
    transformers=[
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("sc", StandardScaler())]), num_cols),
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")),
                          ("oh",  OneHotEncoder(handle_unknown="ignore"))]), cat_cols),
    ],
    remainder="drop"
)

# 6) Modelo MLP (feedforward)
mlp = MLPRegressor(hidden_layer_sizes=(128, 64),
                   activation="relu",
                   solver="adam",
                   alpha=1e-4,
                   learning_rate_init=1e-3,
                   max_iter=500,
                   random_state=RANDOM_STATE,
                   early_stopping=True,
                   n_iter_no_change=10)

pipe = Pipeline([("pre", pre), ("mlp", mlp)])

# 7) Entrenar y evaluar
pipe.fit(X_train, y_train)
pred = pipe.predict(X_test)

mae  = mean_absolute_error(y_test, pred)
rmse = mean_squared_error(y_test, pred, squared=False)
r2   = r2_score(y_test, pred)

print(f"MAE : {mae:,.0f}".replace(",", "."))
print(f"RMSE: {rmse:,.0f}".replace(",", "."))
print(f"R²  : {r2:.3f}")

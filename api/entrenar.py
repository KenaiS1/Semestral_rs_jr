"""Entrena el modelo de riesgo de ACV a partir del CSV limpio en KNIME."""
import json
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

AQUI = Path(__file__).resolve().parent
SEMILLA = 42
# Cortes de prioridad (propuesta: el grupo debe decidirlos y justificarlos)
UMBRAL_MEDIA = 0.05   # cerca de la proporción general de ACV
UMBRAL_ALTA = 0.15    # cerca del triple

df = pd.read_csv(AQUI / "data" / "stroke_limpio.csv")
X, y = df.drop(columns="stroke"), df["stroke"]

numericas = ["age", "avg_glucose_level", "bmi"]
binarias = ["hypertension", "heart_disease"]
categoricas = ["gender", "ever_married", "work_type", "Residence_type", "smoking_status"]

preprocesado = ColumnTransformer([
    ("num", Pipeline([("imputar", SimpleImputer(strategy="median")),
                      ("escalar", StandardScaler())]), numericas),
    ("bin", "passthrough", binarias),
    ("cat", OneHotEncoder(handle_unknown="ignore"), categoricas),
])

# 20 % apartado para la prueba final, con la misma proporción de ACV
X_tr, X_te, y_tr, y_te = train_test_split(
    X, y, test_size=0.2, stratify=y, random_state=SEMILLA)

candidatos = {
    "regresion_logistica": LogisticRegression(max_iter=2000),
    "random_forest": RandomForestClassifier(
        n_estimators=300, min_samples_leaf=20, random_state=SEMILLA),
}
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEMILLA)
resultados = {}
for nombre, clf in candidatos.items():
    modelo = Pipeline([("pre", preprocesado), ("clf", clf)])
    ap = cross_val_score(modelo, X_tr, y_tr, cv=cv, scoring="average_precision")
    resultados[nombre] = ap.mean()
    print(f"{nombre}: PR-AUC en validación = {ap.mean():.3f} (+/- {ap.std():.3f})")

mejor = max(resultados, key=resultados.get)
modelo = Pipeline([("pre", preprocesado), ("clf", candidatos[mejor])]).fit(X_tr, y_tr)
prob = modelo.predict_proba(X_te)[:, 1]

metricas = {
    "modelo": mejor,
    "sklearn": sklearn.__version__,
    "pr_auc": round(average_precision_score(y_te, prob), 3),
    "roc_auc": round(roc_auc_score(y_te, prob), 3),
}
for nombre, corte in [("media_o_alta", UMBRAL_MEDIA), ("alta", UMBRAL_ALTA)]:
    marcado = prob >= corte
    aciertos = int((marcado & (y_te == 1)).sum())
    metricas[nombre] = {
        "umbral": corte,
        "recall": round(aciertos / int(y_te.sum()), 3),
        "precision": round(aciertos / max(int(marcado.sum()), 1), 3),
        "pacientes_marcados": int(marcado.sum()),
    }
metricas["pacientes_prueba"] = len(y_te)
metricas["acv_en_prueba"] = int(y_te.sum())

joblib.dump(modelo, AQUI / "modelo_acv.pkl")
(AQUI / "metricas_modelo.json").write_text(json.dumps(metricas, indent=2), encoding="utf-8")
print(json.dumps(metricas, indent=2))
// Progreso.jsx — Módulo de progreso diario, semanal y mensual
// Requiere Tailwind (ya está en el proyecto). Sin librerías extra.
import { useEffect, useState } from "react";

const API_BASE = "http://localhost:8000";
const ID_USUARIO = localStorage.getItem("id_usuario") || "pablo";

const HABITOS_CFG = [
  { key: "agua",      label: "Agua",      color: "#38bdf8", icon: "💧" },
  { key: "ejercicio", label: "Ejercicio", color: "#4ade80", icon: "🏃" },
  { key: "sueno",     label: "Sueño",     color: "#a78bfa", icon: "😴" },
  { key: "comidas",   label: "Comidas",   color: "#fbbf24", icon: "🍽️" },
];

const DIAS_LETRA = ["D", "L", "M", "X", "J", "V", "S"];

function fetchJSON(url) {
  return fetch(url).then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
}

// medidor circular con conic-gradient (sin librerías)
function Medidor({ pct, color, size = 110 }) {
  const p = Math.min(pct ?? 0, 100);
  return (
    <div
      className="rounded-full flex items-center justify-center"
      style={{
        width: size, height: size,
        background: `conic-gradient(${color} ${p * 3.6}deg, #1e293b 0deg)`,
      }}
    >
      <div className="rounded-full bg-slate-900 flex items-center justify-center" style={{ width: size - 14, height: size - 14 }}>
        <span className="text-white font-bold">{pct != null ? `${Math.round(pct)}%` : "—"}</span>
      </div>
    </div>
  );
}

function TarjetaStat({ titulo, valor, sub, color }) {
  return (
    <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-4 min-w-[130px]">
      <p className="text-slate-400 text-xs uppercase tracking-wide">{titulo}</p>
      <p className="text-2xl font-bold mt-1" style={{ color: color || "#fff" }}>{valor}</p>
      {sub && <p className="text-slate-500 text-xs mt-1">{sub}</p>}
    </div>
  );
}

function BarraDia({ dia, score, label }) {
  const p = score ?? 0;
  return (
    <div className="flex flex-col items-center gap-1 flex-1" title={`${dia}: ${score != null ? score + "%" : "sin datos"}`}>
      <div className="w-full flex items-end justify-center" style={{ height: 120 }}>
        <div
          className="w-6 rounded-t-lg transition-all duration-500"
          style={{ height: `${Math.max(p, 3)}%`, background: score == null ? "#334155" : p >= 80 ? "#4ade80" : p >= 50 ? "#fbbf24" : "#f87171" }}
        />
      </div>
      <span className="text-slate-400 text-xs">{label}</span>
      <span className="text-slate-500 text-[10px]">{score != null ? Math.round(score) : "—"}</span>
    </div>
  );
}

export default function Progreso() {
  const [tab, setTab] = useState("semanal");
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const [cargando, setCargando] = useState(false);

  useEffect(() => {
    setCargando(true);
    setErr(null);
    const url =
      tab === "diario"  ? `${API_BASE}/api/progreso/diario/${ID_USUARIO}` :
      tab === "semanal" ? `${API_BASE}/api/progreso/semanal/${ID_USUARIO}` :
                          `${API_BASE}/api/progreso/mensual/${ID_USUARIO}`;
    fetchJSON(url).then(setData).catch((e) => setErr(e.message)).finally(() => setCargando(false));
  }, [tab]);

  return (
    <div className="min-h-screen bg-slate-900 text-white p-4 md:p-8">
      <div className="max-w-4xl mx-auto">
        <h1 className="text-3xl font-bold mb-1">Tu progreso</h1>
        <p className="text-slate-400 mb-6">Comparado contra tus metas activas</p>

        {/* Tabs */}
        <div className="flex gap-2 mb-6 bg-slate-800/60 border border-slate-700 rounded-2xl p-1 w-fit">
          {["diario", "semanal", "mensual"].map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-4 py-2 rounded-xl text-sm font-medium capitalize transition ${
                tab === t ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {cargando && <p className="text-slate-400">Cargando…</p>}
        {err && (
          <div className="bg-red-900/40 border border-red-700 rounded-2xl p-4">
            <p className="font-bold text-red-300">Error al cargar el progreso</p>
            <p className="text-sm text-red-200/70">{err} — ¿el backend está corriendo en {API_BASE}?</p>
          </div>
        )}

        {/* ── VISTA DIARIA ── */}
        {!cargando && data && tab === "diario" && (
          <div>
            {!data.tiene_registro ? (
              <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-6 text-center">
                <p className="text-slate-300">Hoy ({data.fecha}) aún no registras tus hábitos.</p>
              </div>
            ) : (
              <>
                <div className="flex flex-wrap gap-3 mb-6">
                  <TarjetaStat titulo="Día" valor={data.fecha} />
                  <TarjetaStat titulo="Score general" valor={`${data.dia.score_general}%`}
                    color={data.dia.score_general >= 80 ? "#4ade80" : data.dia.score_general >= 50 ? "#fbbf24" : "#f87171"} />
                  <TarjetaStat titulo="Racha" valor={`${data.racha_dias} días`} sub="score ≥ 50%" color="#38bdf8" />
                </div>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  {HABITOS_CFG.map((h) => {
                    const d = data.dia.detalle[h.key];
                    return (
                      <div key={h.key} className="bg-slate-800/60 border border-slate-700 rounded-2xl p-4 flex flex-col items-center gap-3">
                        <Medidor pct={d?.porcentaje} color={h.color} size={100} />
                        <p className="text-sm text-slate-300">{h.icon} {h.label}</p>
                        <p className="text-xs text-slate-500">
                          {d?.valor ?? "—"} / {d?.meta ?? "—"} {d?.unidad}
                          {d?.cumplio && " ✅"}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        )}

        {/* ── VISTA SEMANAL ── */}
        {!cargando && data && tab === "semanal" && (
          <div>
            <div className="flex flex-wrap gap-3 mb-6">
              <TarjetaStat titulo="Score semanal" valor={data.score_semanal != null ? `${data.score_semanal}%` : "—"}
                color={data.score_semanal >= 80 ? "#4ade80" : data.score_semanal >= 50 ? "#fbbf24" : "#f87171"} />
              <TarjetaStat titulo="Racha" valor={`${data.racha_dias} días`} color="#38bdf8" />
              <TarjetaStat titulo="Prom. agua" valor={`${data.promedios.agua ?? "—"} L`} sub={`meta ${data.metas.agua ?? "—"} L`} color="#38bdf8" />
              <TarjetaStat titulo="Prom. ejercicio" valor={`${data.promedios.ejercicio ?? "—"} min`} color="#4ade80" />
              {data.tendencia && (
                <TarjetaStat titulo="Tendencia"
                  valor={data.tendencia.direccion === "subiendo" ? "📈 Subiendo" : data.tendencia.direccion === "bajando" ? "📉 Bajando" : "➡️ Estable"}
                  sub={`${data.tendencia.variacion_pct >= 0 ? "+" : ""}${data.tendencia.variacion_pct}% entre mitades`}
                  color={data.tendencia.direccion === "subiendo" ? "#4ade80" : data.tendencia.direccion === "bajando" ? "#f87171" : "#fbbf24"} />
              )}
            </div>
            <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-5 mb-4">
              <p className="text-slate-400 text-sm mb-4">{data.desde} → {data.hasta}</p>
              <div className="flex gap-2">
                {data.dias.map((d) => {
                  const f = new Date(d.fecha + "T12:00:00");
                  return <BarraDia key={d.fecha} dia={d.fecha} score={d.score?.score_general ?? null} label={DIAS_LETRA[f.getDay()]} />;
                })}
              </div>
            </div>
          </div>
        )}

        {/* ── VISTA MENSUAL ── */}
        {!cargando && data && tab === "mensual" && (
          <div>
            <div className="flex flex-wrap gap-3 mb-6">
              <TarjetaStat titulo="Mes" valor={data.mes} />
              <TarjetaStat titulo="Días registrados" valor={`${data.dias_registrados}`} />
              <TarjetaStat titulo="Días cumpliendo meta agua"
                valor={`${data.dias_cumplio_meta_agua} 💧`} color="#38bdf8" />
              <TarjetaStat titulo="Total agua del mes" valor={`${data.totales.agua} L`} color="#38bdf8" />
              <TarjetaStat titulo="Total ejercicio" valor={`${data.totales.ejercicio} min`} color="#4ade80" />
              {data.vs_mes_anterior && (
                <TarjetaStat titulo="vs mes anterior"
                  valor={`${data.vs_mes_anterior.variacion_pct >= 0 ? "+" : ""}${data.vs_mes_anterior.variacion_pct}%`}
                  sub={`${data.vs_mes_anterior.promedio_mes_anterior} L → ${data.promedios.agua} L prom.`}
                  color={data.vs_mes_anterior.variacion_pct >= 0 ? "#4ade80" : "#f87171"} />
              )}
            </div>
            <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-5 mb-4">
              <p className="text-slate-400 text-sm mb-4">Agua diaria (L) — {data.metas.agua ? `meta ${data.metas.agua} L` : "sin meta"}</p>
              <div className="flex items-end gap-[2px]" style={{ height: 100 }}>
                {data.series.map((s) => (
                  <div
                    key={s.dia}
                    className="flex-1 rounded-t"
                    title={`${s.fecha}: ${s.agua != null ? s.agua + " L" : "sin datos"}`}
                    style={{
                      height: s.agua != null ? `${Math.min((s.agua / (data.metas.agua || 3)) * 100, 100)}%` : "4%",
                      background: s.agua == null ? "#334155" : s.agua >= (data.metas.agua || 3) ? "#4ade80" : "#38bdf8",
                      opacity: s.agua == null ? 0.5 : 1,
                    }}
                  />
                ))}
              </div>
              <div className="flex justify-between text-slate-500 text-[10px] mt-1">
                <span>día 1</span><span>15</span><span>{data.series.length}</span>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <TarjetaStat titulo="Prom. agua" valor={`${data.promedios.agua ?? "—"} L`} color="#38bdf8" />
              <TarjetaStat titulo="Prom. ejercicio" valor={`${data.promedios.ejercicio ?? "—"} min`} color="#4ade80" />
              <TarjetaStat titulo="Prom. sueño" valor={`${data.promedios.sueno ?? "—"} h`} color="#a78bfa" />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

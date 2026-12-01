import { useEffect, useState } from "react";
import RingCluster from "../components/RingCluster";
import BarrasNutricionales from "../components/BarrasNutricionales";

const API_URL = "http://localhost:8000";

function idUsuarioActual() {
  return localStorage.getItem("agentsync_id_usuario") || "demo-pablo";
}

export default function Dashboard({ user, onIrARegistro }) {
  const [ringValues, setRingValues] = useState({ exercise: 0, water: 0, food: 0, sleep: 0 });
  const [stats, setStats] = useState(null);
  const [recomendaciones, setRecomendaciones] = useState([]);
  const [cargandoRecomendacion, setCargandoRecomendacion] = useState(false);
  const [generadaAhora, setGeneradaAhora] = useState(false);
  const [errorRecomendacion, setErrorRecomendacion] = useState(false);
  const [errorConexion, setErrorConexion] = useState(false);
  const [resumenNutricional, setResumenNutricional] = useState(null);
  const [metasNutricionales, setMetasNutricionales] = useState(null);

  useEffect(() => {
    cargarResumen();
    cargarRecomendacion(false);
    cargarNutricion();
  }, []);

  async function cargarNutricion() {
    try {
      const res = await fetch(`${API_URL}/api/nutricion/resumen-hoy/${idUsuarioActual()}`);
      const data = await res.json();
      setResumenNutricional(data.consumido);
      setMetasNutricionales(data.metas);
    } catch {
      // sin conexión, la barra se queda vacía — no bloquea el resto del dashboard
    }
  }

  async function cargarResumen() {
    const idUsuario = idUsuarioActual();
    try {
      const [resResumen, resPerfil] = await Promise.all([
        fetch(`${API_URL}/api/usuarios/${idUsuario}/resumen`),
        fetch(`${API_URL}/api/usuarios/${idUsuario}/perfil`),
      ]);
      const resumen = await resResumen.json();
      const perfilData = await resPerfil.json();

      const hoy = new Date().toLocaleDateString("en-CA"); // formato YYYY-MM-DD en hora LOCAL, no UTC
      const registroHoy = resumen.registros?.find((r) => r.fecha === hoy) || {};

      const metaAgua = resumen.metas_activas?.find((m) => m.tipo_meta === "agua")?.valor_objetivo ?? 2.5;
      const metaEjercicio = resumen.metas_activas?.find((m) => m.tipo_meta === "ejercicio")?.valor_objetivo ?? 30;
      const metaSueno = perfilData.perfil?.horas_sueno_objetivo ?? 8;
      const metaComidas = 4;

      const agua = registroHoy.agua_litros ?? 0;
      const ejercicio = registroHoy.minutos_ejercicio ?? 0;
      const comidas = registroHoy.comidas_realizadas ?? 0;
      const sueno = registroHoy.horas_sueno ?? 0;

      setRingValues({
        exercise: Math.min(1, ejercicio / metaEjercicio),
        water: Math.min(1, agua / metaAgua),
        food: Math.min(1, comidas / metaComidas),
        sleep: Math.min(1, sueno / metaSueno),
      });

      setStats([
        { key: "exercise", label: "Ejercicio", value: ejercicio, unit: "min", goal: `de ${metaEjercicio} min`, color: "#B4FF3D" },
        { key: "water", label: "Agua", value: agua, unit: "L", goal: `de ${metaAgua} L`, color: "#33C5FF" },
        { key: "food", label: "Comida", value: comidas, unit: `/${metaComidas}`, goal: "comidas hoy", color: "#FF6B4A" },
        { key: "sleep", label: "Sueño", value: sueno, unit: "h", goal: `de ${metaSueno} h`, color: "#9B8CFF" },
      ]);
      setErrorConexion(false);
    } catch {
      setErrorConexion(true);
    }
  }

  async function cargarRecomendacion(forzar) {
    setCargandoRecomendacion(true);
    setErrorRecomendacion(false);
    const idUsuario = idUsuarioActual();
    try {
      const res = await fetch(`${API_URL}/api/recomendaciones/${idUsuario}${forzar ? "?forzar=true" : ""}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      // Mostramos las 2-3 que generó el modelo: pagamos por todas, las usamos todas.
      setRecomendaciones(data.recomendaciones || []);
      setGeneradaAhora(Boolean(data.generadas_ahora));
    } catch {
      setRecomendaciones([]);
      setErrorRecomendacion(true);
    } finally {
      setCargandoRecomendacion(false);
    }
  }

  return (
    <div className="px-6 pt-14 pb-28 max-w-md mx-auto">
      <div className="mb-5 animate-rise">
        <BarrasNutricionales resumen={resumenNutricional} metas={metasNutricionales} titulo="Meta diaria" />
      </div>

      <div className="animate-rise">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-ink-secondary text-sm font-medium">Hoy, {formatDate()}</p>
            <h1 className="font-display text-3xl font-semibold mt-1">
              Qué tal, {user?.nombre || "atleta"}
            </h1>
          </div>
          <button
            onClick={onIrARegistro}
            className="bg-ring-exercise text-base-bg text-xs font-semibold rounded-full px-4 py-2.5 shrink-0"
          >
            Registrar día
          </button>
        </div>
      </div>

      {errorConexion && (
        <p className="text-ring-food text-xs mt-3">
          No pude conectarme al backend — ¿está corriendo uvicorn en localhost:8000?
        </p>
      )}

      <div className="flex justify-center my-10 animate-rise" style={{ animationDelay: "100ms" }}>
        <RingCluster values={ringValues} />
      </div>

      <div className="grid grid-cols-2 gap-3">
        {(stats || []).map((s, i) => (
          <div
            key={s.key}
            className="bg-base-surface border border-base-border rounded-2xl p-4 animate-rise"
            style={{ animationDelay: `${200 + i * 60}ms` }}
          >
            <div className="flex items-center gap-2 mb-3">
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: s.color }} />
              <span className="text-ink-secondary text-xs font-medium">{s.label}</span>
            </div>
            <div className="flex items-baseline gap-1">
              <span className="font-display text-3xl font-semibold">{s.value}</span>
              <span className="text-ink-secondary text-sm">{s.unit}</span>
            </div>
            <p className="text-ink-muted text-xs mt-1">{s.goal}</p>
          </div>
        ))}
      </div>

      <div
        className="mt-6 bg-gradient-to-br from-ring-exercise/15 to-transparent border border-ring-exercise/30 rounded-2xl p-5 animate-rise"
        style={{ animationDelay: "460ms" }}
      >
        <div className="flex items-center gap-2.5 mb-3">
          <span className="text-xl" aria-hidden="true">💡</span>
          <div>
            <p className="text-ring-exercise text-xs font-semibold">Tu agente sugiere</p>
            <p className="text-ink-muted text-[11px]">Con tus datos reales de esta semana</p>
          </div>
        </div>

        {cargandoRecomendacion ? (
          <p className="text-ink-primary text-sm leading-relaxed min-h-[42px]">Pensando en algo útil para ti...</p>
        ) : recomendaciones.length > 0 ? (
          <div className="space-y-3">
            {recomendaciones.map((r, i) => (
              <div key={`${r.tipo_habito}-${i}`} className="flex gap-2.5">
                <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-ring-exercise shrink-0" />
                <div>
                  <p className="text-ink-primary text-sm leading-relaxed">{r.descripcion}</p>
                  <p className="text-ink-muted text-[10px] uppercase tracking-wide mt-0.5">{r.tipo_habito}</p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-ink-primary text-sm leading-relaxed min-h-[42px]">
            Todavía no hay recomendaciones — tocá el botón para generar una.
          </p>
        )}

        {errorRecomendacion && !cargandoRecomendacion && (
          <p className="text-ring-food text-[11px] mt-2">
            No pude generarla. Revisá que el backend esté corriendo e intentá de nuevo.
          </p>
        )}
        {generadaAhora && !cargandoRecomendacion && !errorRecomendacion && (
          <p className="text-ring-exercise/80 text-[10px] mt-2">✨ Generada recién para vos</p>
        )}

        <button
          type="button"
          onClick={() => cargarRecomendacion(true)}
          disabled={cargandoRecomendacion}
          aria-label="Generar una nueva sugerencia de hábitos"
          className="mt-4 w-full flex items-center justify-center gap-2 rounded-full border border-ring-exercise/50 bg-ring-exercise/15 py-3 text-xs font-semibold text-ring-exercise transition hover:bg-ring-exercise/25 active:scale-[0.98] disabled:opacity-50"
        >
          <span aria-hidden="true">{cargandoRecomendacion ? "⏳" : "✨"}</span>
          {cargandoRecomendacion ? "Generando sugerencia..." : "Generar nueva sugerencia"}
        </button>
      </div>
    </div>
  );
}

function formatDate() {
  return new Date().toLocaleDateString("es-PE", { weekday: "long", day: "numeric", month: "long" });
}

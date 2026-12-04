<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const consultas = ref([]);
const directorio = ref([]);
const idProfesional = ref("");
const motivo = ref("");
const fechaHora = ref("");
const error = ref("");
const mensaje = ref("");

onMounted(async () => {
  await Promise.all([cargarConsultas(), cargarDirectorio()]);
});

async function cargarConsultas() {
  try {
    consultas.value = (await api("/hs/consultas")).consultas;
  } catch (e) {
    error.value = e.message;
  }
}

async function cargarDirectorio() {
  try {
    directorio.value = (await api("/hs/directorio")).profesionales;
  } catch (e) {
    error.value = e.message;
  }
}

async function solicitarConsulta() {
  error.value = "";
  mensaje.value = "";
  try {
    const r = await api("/hs/consultas", {
      metodo: "POST",
      cuerpo: {
        id_profesional: parseInt(idProfesional.value),
        motivo: motivo.value,
        fecha_hora: fechaHora.value || undefined,
      },
    });
    consultas.value.unshift(r.consulta);
    idProfesional.value = "";
    motivo.value = "";
    fechaHora.value = "";
    mensaje.value = "Consulta solicitada correctamente.";
  } catch (e) {
    error.value = e.message;
  }
}

async function cambiarEstado(id, nuevoEstado) {
  error.value = "";
  try {
    const r = await api(`/hs/consultas/${id}`, { metodo: "PATCH", cuerpo: { estado: nuevoEstado } });
    const idx = consultas.value.findIndex((c) => c.id === id);
    if (idx >= 0) consultas.value[idx] = r.consulta ?? { ...consultas.value[idx], estado: nuevoEstado };
  } catch (e) {
    error.value = e.message;
  }
}

async function cambiarConsentimiento(id, valor) {
  error.value = "";
  try {
    const r = await api(`/hs/consultas/${id}/consentimiento`, {
      metodo: "PATCH",
      cuerpo: { consentimiento_wearable: valor },
    });
    const idx = consultas.value.findIndex((c) => c.id === id);
    if (idx >= 0) consultas.value[idx] = r.consulta ?? { ...consultas.value[idx], consentimiento_wearable: valor ? 1 : 0 };
  } catch (e) {
    error.value = e.message;
  }
}

const esPaciente = sesion.usuario?.rol === "paciente";
const esProfesional = sesion.usuario?.rol === "profesional";

// Métricas del paciente (vista profesional)
const metricasConsulta = ref({});  // { id_consulta: { wearables, expandido } }

async function verMetricasPaciente(consulta) {
  const key = consulta.id;
  if (metricasConsulta.value[key]?.expandido) {
    metricasConsulta.value[key].expandido = false;
    return;
  }
  try {
    const r = await api(`/hs/wearables/paciente/${consulta.id_paciente}`);
    const wearablesConMetricas = await Promise.all(
      (r.wearables || []).map(async (w) => {
        const mr = await api(`/hs/wearables/${w.id}/metricas`);
        return { ...w, metricas: mr.metricas || [] };
      })
    );
    metricasConsulta.value[key] = { wearables: wearablesConMetricas, expandido: true };
  } catch (e) {
    error.value = e.message;
  }
}

function etiquetaEstado(e) {
  return { solicitada: "Solicitada", confirmada: "Confirmada", rechazada: "Rechazada", completada: "Completada" }[e] ?? e;
}
function claseEstado(e) {
  return { solicitada: "warning", confirmada: "success", rechazada: "danger", completada: "secondary" }[e] ?? "light";
}
</script>

<template>
  <div class="col-lg-10">
    <h1 class="h3 mb-4">Consultas virtuales</h1>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Formulario solo para pacientes -->
    <div v-if="esPaciente" class="card mb-4">
      <div class="card-header fw-semibold">Solicitar consulta</div>
      <div class="card-body">
        <form class="row g-2" @submit.prevent="solicitarConsulta">
          <div class="col-md-5">
            <select v-model="idProfesional" class="form-select" required>
              <option value="">— Seleccione un profesional —</option>
              <option v-for="p in directorio" :key="p.id" :value="p.id">
                {{ p.nombre }} — {{ p.especialidad || "Medicina General" }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <input v-model="motivo" class="form-control" placeholder="Motivo de la consulta" required />
          </div>
          <div class="col-md-3">
            <input v-model="fechaHora" type="datetime-local" class="form-control" title="Fecha y hora sugerida (opcional)" />
          </div>
          <div class="col-md-1">
            <button class="btn btn-dark w-100">Solicitar</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Lista de consultas -->
    <div v-if="consultas.length === 0" class="text-muted">No hay consultas aún.</div>
    <div v-for="c in consultas" :key="c.id" class="card mb-3">
      <div class="card-body">
        <div class="d-flex justify-content-between align-items-start mb-2">
          <div>
            <h5 class="mb-1">
              <span v-if="esPaciente">Dr(a). {{ c.profesional }}</span>
              <span v-else>Paciente: {{ c.paciente }}</span>
            </h5>
            <p class="mb-1 text-muted small">{{ c.motivo }}</p>
            <small class="text-muted">{{ c.fecha_hora ? new Date(c.fecha_hora).toLocaleDateString() : 'Sin fecha agendada' }}</small>
          </div>
          <span :class="`badge bg-${claseEstado(c.estado)} fs-6`">{{ etiquetaEstado(c.estado) }}</span>
        </div>

        <!-- Acciones del profesional -->
        <div v-if="esProfesional && c.estado === 'solicitada'" class="d-flex gap-2 mt-2">
          <button class="btn btn-success btn-sm" @click="cambiarEstado(c.id, 'confirmada')">Confirmar</button>
          <button class="btn btn-danger btn-sm" @click="cambiarEstado(c.id, 'rechazada')">Rechazar</button>
        </div>
        <div v-if="esProfesional && c.estado === 'confirmada'" class="d-flex gap-2 mt-2">
          <button class="btn btn-secondary btn-sm" @click="cambiarEstado(c.id, 'completada')">Marcar completada</button>
          <button v-if="c.consentimiento_wearable" class="btn btn-info btn-sm" @click="verMetricasPaciente(c)">
            {{ metricasConsulta[c.id]?.expandido ? 'Ocultar métricas' : 'Ver métricas wearable' }}
          </button>
        </div>
        <div v-if="esProfesional && c.estado === 'completada' && c.consentimiento_wearable" class="mt-2">
          <button class="btn btn-info btn-sm" @click="verMetricasPaciente(c)">
            {{ metricasConsulta[c.id]?.expandido ? 'Ocultar métricas' : 'Ver métricas wearable' }}
          </button>
        </div>

        <!-- Panel de métricas del paciente (profesional) -->
        <div v-if="esProfesional && metricasConsulta[c.id]?.expandido" class="mt-3">
          <div v-for="w in metricasConsulta[c.id].wearables" :key="w.id" class="mb-3">
            <h6 class="fw-semibold">{{ w.nombre }}</h6>
            <div v-if="w.metricas.length === 0" class="text-muted small">Sin métricas registradas.</div>
            <table v-else class="table table-sm table-bordered">
              <thead><tr><th>Tipo</th><th>Valor</th><th>Unidad</th><th>Fecha</th></tr></thead>
              <tbody>
                <tr v-for="m in w.metricas" :key="m.id">
                  <td>{{ m.tipo_metrica }}</td>
                  <td>{{ m.valor }}</td>
                  <td>{{ m.unidad }}</td>
                  <td>{{ new Date(m.registrado_en).toLocaleString() }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- Consentimiento wearable (paciente en consulta confirmada) -->
        <div v-if="esPaciente && c.estado === 'confirmada'" class="mt-2">
          <div class="form-check form-switch">
            <input
              class="form-check-input"
              type="checkbox"
              :id="`consent-${c.id}`"
              :checked="c.consentimiento_wearable"
              @change="cambiarConsentimiento(c.id, $event.target.checked)"
            />
            <label class="form-check-label" :for="`consent-${c.id}`">
              Autorizar al profesional a ver mis métricas de wearables
            </label>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
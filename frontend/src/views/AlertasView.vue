<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const alertas = ref([]);
const historial = ref([]);
const tipoMetrica = ref("frecuencia_cardiaca");
const operador = ref("mayor_que");
const umbral = ref("");
const error = ref("");
const mensaje = ref("");
const mostrarHistorial = ref(false);

const METRICAS = [
  "frecuencia_cardiaca",
  "saturacion_oxigeno",
  "presion_sistolica",
  "glucosa",
  "pasos",
  "horas_sueno",
];

onMounted(cargarAlertas);

async function cargarAlertas() {
  try {
    alertas.value = (await api("/hs/alertas")).alertas;
  } catch (e) {
    error.value = e.message;
  }
}

async function crearAlerta() {
  error.value = "";
  mensaje.value = "";
  try {
    const r = await api("/hs/alertas", {
      metodo: "POST",
      cuerpo: {
        tipo_metrica: tipoMetrica.value,
        operador: operador.value,
        umbral: parseFloat(umbral.value),
      },
    });
    alertas.value.unshift(r.alerta);
    umbral.value = "";
    mensaje.value = "Alerta creada.";
  } catch (e) {
    error.value = e.message;
  }
}

async function toggleAlerta(a) {
  error.value = "";
  try {
    const r = await api(`/hs/alertas/${a.id}`, {
      metodo: "PATCH",
      cuerpo: { activa: a.activa ? 0 : 1 },
    });
    const idx = alertas.value.findIndex((x) => x.id === a.id);
    if (idx >= 0) alertas.value[idx] = r.alerta;
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminarAlerta(id) {
  if (!confirm("¿Eliminar esta alerta?")) return;
  error.value = "";
  try {
    await api(`/hs/alertas/${id}`, { metodo: "DELETE" });
    alertas.value = alertas.value.filter((a) => a.id !== id);
  } catch (e) {
    error.value = e.message;
  }
}

async function verHistorial() {
  error.value = "";
  mostrarHistorial.value = !mostrarHistorial.value;
  if (mostrarHistorial.value && historial.value.length === 0) {
    try {
      historial.value = (await api("/hs/alertas/historial")).historial;
    } catch (e) {
      error.value = e.message;
    }
  }
}
</script>

<template>
  <div class="col-lg-10">
    <h1 class="h3 mb-4">Alertas de salud</h1>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Nueva alerta -->
    <div class="card mb-4">
      <div class="card-header fw-semibold">Nueva alerta</div>
      <div class="card-body">
        <form class="row g-2" @submit.prevent="crearAlerta">
          <div class="col-md-4">
            <select v-model="tipoMetrica" class="form-select" required>
              <option v-for="m in METRICAS" :key="m" :value="m">{{ m.replace(/_/g, " ") }}</option>
            </select>
          </div>
          <div class="col-md-3">
            <select v-model="operador" class="form-select">
              <option value="mayor_que">Mayor que</option>
              <option value="menor_que">Menor que</option>
            </select>
          </div>
          <div class="col-md-3">
            <input v-model="umbral" type="number" step="0.1" class="form-control" placeholder="Umbral" required />
          </div>
          <div class="col-md-2">
            <button class="btn btn-dark w-100">Crear</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Lista de alertas activas -->
    <div v-if="alertas.length === 0" class="text-muted mb-3">No tienes alertas configuradas.</div>
    <div v-for="a in alertas" :key="a.id" class="card mb-2">
      <div class="card-body d-flex justify-content-between align-items-center py-2">
        <div>
          <strong>{{ a.tipo_metrica.replace(/_/g, " ") }}</strong>
          {{ a.operador === "mayor_que" ? ">" : "<" }}
          <span class="badge bg-secondary">{{ a.umbral }}</span>
        </div>
        <div class="d-flex gap-2 align-items-center">
          <span :class="`badge ${a.activa ? 'bg-success' : 'bg-secondary'}`">
            {{ a.activa ? "Activa" : "Inactiva" }}
          </span>
          <button class="btn btn-outline-secondary btn-sm" @click="toggleAlerta(a)">
            {{ a.activa ? "Desactivar" : "Activar" }}
          </button>
          <button class="btn btn-outline-danger btn-sm" @click="eliminarAlerta(a.id)">Eliminar</button>
        </div>
      </div>
    </div>

    <!-- Historial -->
    <button class="btn btn-outline-dark btn-sm mt-3" @click="verHistorial">
      {{ mostrarHistorial ? "Ocultar historial" : "Ver historial de disparos" }}
    </button>
    <div v-if="mostrarHistorial" class="mt-3">
      <div v-if="historial.length === 0" class="text-muted">Sin disparos registrados.</div>
      <table v-else class="table table-sm table-bordered">
        <thead class="table-dark">
          <tr>
            <th>Alerta</th>
            <th>Valor detectado</th>
            <th>Fecha</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="h in historial" :key="h.id">
            <td>#{{ h.id_alerta }}</td>
            <td>{{ h.valor_detectado }}</td>
            <td>{{ new Date(h.disparada_en).toLocaleString() }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const wearables = ref([]);
const metricas = ref([]);
const wearableSeleccionado = ref(null);
const nombre = ref("");
const modelo = ref("");
const tokenExterno = ref("");
const error = ref("");
const mensaje = ref("");
const cargando = ref(false);

onMounted(cargarWearables);

async function cargarWearables() {
  try {
    wearables.value = (await api("/hs/wearables")).wearables;
  } catch (e) {
    error.value = e.message;
  }
}

async function agregarWearable() {
  error.value = "";
  mensaje.value = "";
  try {
    const r = await api("/hs/wearables", {
      metodo: "POST",
      cuerpo: { nombre: nombre.value, modelo: modelo.value, token_externo: tokenExterno.value },
    });
    wearables.value.push(r.wearable);
    nombre.value = "";
    modelo.value = "";
    tokenExterno.value = "";
    mensaje.value = "Wearable registrado.";
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminarWearable(id) {
  if (!confirm("¿Eliminar este wearable?")) return;
  error.value = "";
  try {
    await api(`/hs/wearables/${id}`, { metodo: "DELETE" });
    wearables.value = wearables.value.filter((w) => w.id !== id);
    if (wearableSeleccionado.value?.id === id) {
      wearableSeleccionado.value = null;
      metricas.value = [];
    }
  } catch (e) {
    error.value = e.message;
  }
}

async function importarMetricas(w) {
  error.value = "";
  mensaje.value = "";
  cargando.value = true;
  try {
    const r = await api(`/hs/wearables/${w.id}/importar`, { metodo: "POST", cuerpo: { dias: 1 } });
    mensaje.value = `Importadas ${r.importadas} métricas de "${w.nombre}".`;
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}

async function verMetricas(w) {
  error.value = "";
  wearableSeleccionado.value = w;
  try {
    metricas.value = (await api(`/hs/wearables/${w.id}/metricas`)).metricas;
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-10">
    <h1 class="h3 mb-4">Mis wearables</h1>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Formulario nuevo wearable -->
    <div class="card mb-4">
      <div class="card-header fw-semibold">Registrar dispositivo</div>
      <div class="card-body">
        <form class="row g-2" @submit.prevent="agregarWearable">
          <div class="col-md-4">
            <input v-model="nombre" class="form-control" placeholder="Nombre (ej. Mi pulsera)" required />
          </div>
          <div class="col-md-4">
            <input v-model="modelo" class="form-control" placeholder="Modelo (ej. SmartBand 3)" />
          </div>
          <div class="col-md-3">
            <input v-model="tokenExterno" class="form-control" placeholder="Token API externo" />
          </div>
          <div class="col-md-1">
            <button class="btn btn-dark w-100">Guardar</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Lista de wearables -->
    <div v-if="wearables.length === 0" class="text-muted">No tienes dispositivos registrados.</div>
    <div v-for="w in wearables" :key="w.id" class="card mb-3">
      <div class="card-body d-flex justify-content-between align-items-start">
        <div>
          <h5 class="mb-1">{{ w.nombre }}</h5>
          <small class="text-muted">{{ w.modelo || "Sin modelo" }} — token: {{ w.token_externo || "—" }}</small>
        </div>
        <div class="d-flex gap-2">
          <button class="btn btn-outline-secondary btn-sm" :disabled="cargando" @click="importarMetricas(w)">
            <span v-if="cargando">Importando…</span>
            <span v-else>Importar métricas</span>
          </button>
          <button class="btn btn-outline-primary btn-sm" @click="verMetricas(w)">Ver métricas</button>
          <button class="btn btn-outline-danger btn-sm" @click="eliminarWearable(w.id)">Eliminar</button>
        </div>
      </div>
    </div>

    <!-- Panel de métricas -->
    <div v-if="wearableSeleccionado" class="mt-4">
      <h2 class="h5">Métricas de "{{ wearableSeleccionado.nombre }}"</h2>
      <div v-if="metricas.length === 0" class="text-muted">Sin métricas. Importa primero.</div>
      <table v-else class="table table-sm table-bordered mt-2">
        <thead class="table-dark">
          <tr>
            <th>Tipo</th>
            <th>Valor</th>
            <th>Unidad</th>
            <th>Registrado</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in metricas" :key="m.id">
            <td>{{ m.tipo_metrica }}</td>
            <td>{{ m.valor }}</td>
            <td>{{ m.unidad }}</td>
            <td>{{ new Date(m.registrado_en).toLocaleString() }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

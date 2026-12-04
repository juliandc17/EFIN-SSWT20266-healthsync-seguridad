<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const pendientes = ref([]);
const profesionales = ref([]);
const error = ref("");
const mensaje = ref("");
const pestana = ref("pendientes");

onMounted(async () => {
  await Promise.all([cargarPendientes(), cargarProfesionales()]);
});

async function cargarPendientes() {
  try {
    pendientes.value = (await api("/hs/admin/pendientes")).pendientes;
  } catch (e) {
    error.value = e.message;
  }
}

async function cargarProfesionales() {
  try {
    profesionales.value = (await api("/hs/admin/profesionales")).profesionales;
  } catch (e) {
    error.value = e.message;
  }
}

async function aprobar(id) {
  error.value = "";
  try {
    await api(`/hs/admin/aprobar/${id}`, { metodo: "POST", cuerpo: {} });
    pendientes.value = pendientes.value.filter((p) => p.id !== id);
    mensaje.value = `Profesional #${id} aprobado.`;
    await cargarProfesionales();
  } catch (e) {
    error.value = e.message;
  }
}

async function rechazar(id) {
  error.value = "";
  try {
    await api(`/hs/admin/rechazar/${id}`, { metodo: "POST", cuerpo: {} });
    pendientes.value = pendientes.value.filter((p) => p.id !== id);
    mensaje.value = `Profesional #${id} rechazado.`;
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-10">
    <h1 class="h3 mb-4">Panel de administración</h1>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Tabs -->
    <ul class="nav nav-tabs mb-3">
      <li class="nav-item">
        <button
          :class="`nav-link ${pestana === 'pendientes' ? 'active' : ''}`"
          @click="pestana = 'pendientes'"
        >
          Solicitudes pendientes
          <span v-if="pendientes.length" class="badge bg-warning text-dark ms-1">{{ pendientes.length }}</span>
        </button>
      </li>
      <li class="nav-item">
        <button
          :class="`nav-link ${pestana === 'profesionales' ? 'active' : ''}`"
          @click="pestana = 'profesionales'"
        >
          Profesionales activos
        </button>
      </li>
    </ul>

    <!-- Pendientes -->
    <div v-if="pestana === 'pendientes'">
      <div v-if="pendientes.length === 0" class="text-muted">Sin solicitudes pendientes.</div>
      <div v-for="p in pendientes" :key="p.id" class="card mb-3">
        <div class="card-body d-flex justify-content-between align-items-start">
          <div>
            <h5 class="mb-1">{{ p.nombre }}</h5>
            <p class="mb-0 text-muted small">{{ p.email }}</p>
            <p class="mb-0 text-muted small">Especialidad: {{ p.especialidad || "No indicada" }}</p>
            <small class="text-muted">Registrado: {{ new Date(p.creada_en).toLocaleDateString() }}</small>
          </div>
          <div class="d-flex gap-2">
            <button class="btn btn-success btn-sm" @click="aprobar(p.id)">Aprobar</button>
            <button class="btn btn-danger btn-sm" @click="rechazar(p.id)">Rechazar</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Profesionales activos -->
    <div v-if="pestana === 'profesionales'">
      <div v-if="profesionales.length === 0" class="text-muted">Sin profesionales aprobados aún.</div>
      <table v-else class="table table-bordered table-sm">
        <thead class="table-dark">
          <tr>
            <th>#</th>
            <th>Nombre</th>
            <th>Email</th>
            <th>Especialidad</th>
            <th>Estado</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in profesionales" :key="p.id">
            <td>{{ p.id }}</td>
            <td>{{ p.nombre }}</td>
            <td>{{ p.email }}</td>
            <td>{{ p.especialidad || "—" }}</td>
            <td><span class="badge bg-success">Activo</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

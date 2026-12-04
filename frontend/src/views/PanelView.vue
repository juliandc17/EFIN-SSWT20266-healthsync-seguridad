<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const cuenta = ref(null);
const nombre = ref("");
const especialidad = ref("");
const mensaje = ref("");
const error = ref("");
const codigoReferido = ref("");

onMounted(async () => {
  try {
    cuenta.value = (await api(`/cuentas/${sesion.usuario.id}`)).cuenta;
    nombre.value = cuenta.value.nombre;
    especialidad.value = cuenta.value.especialidad || "";
    codigoReferido.value = cuenta.value.codigo_referido || "";
  } catch (e) {
    error.value = e.message;
  }
});

async function guardarPerfil() {
  mensaje.value = "";
  error.value = "";
  try {
    const r = await api("/hs/perfil", {
      metodo: "PATCH",
      cuerpo: { nombre: nombre.value, especialidad: especialidad.value },
    });
    cuenta.value = r.cuenta;
    sesion.iniciar({ ...sesion.usuario, nombre: r.cuenta.nombre });
    mensaje.value = "Perfil actualizado.";
  } catch (e) {
    error.value = e.message;
  }
}

function copiarCodigo() {
  if (codigoReferido.value) {
    navigator.clipboard.writeText(codigoReferido.value).then(() => {
      mensaje.value = "Código copiado al portapapeles.";
    });
  }
}
</script>

<template>
  <div class="col-lg-8">
    <h1 class="h3">Mi panel — HealthSync</h1>
    <p v-if="cuenta" class="text-muted">
      Rol: <strong>{{ cuenta.rol }}</strong>
      <span v-if="cuenta.es_premium" class="badge bg-warning text-dark ms-2">Premium</span>
    </p>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Resumen de cuenta (solo pacientes) -->
    <div v-if="cuenta && cuenta.rol === 'paciente'" class="row g-3 mb-4">
      <div class="col-6 col-md-3">
        <div class="card text-center">
          <div class="card-body py-2">
            <div class="fs-4 fw-bold">{{ cuenta.creditos ?? 0 }}</div>
            <small class="text-muted">Créditos</small>
          </div>
        </div>
      </div>
      <div class="col-6 col-md-3">
        <div class="card text-center">
          <div class="card-body py-2">
            <div class="fs-4 fw-bold">{{ cuenta.puntos_referido ?? 0 }}</div>
            <small class="text-muted">Puntos referidos</small>
          </div>
        </div>
      </div>
    </div>

    <!-- Código de referidos -->
    <div v-if="codigoReferido && cuenta?.rol === 'paciente'" class="mb-4">
      <h2 class="h5">Tu código de referido</h2>
      <div class="input-group" style="max-width:320px">
        <input :value="codigoReferido" class="form-control font-monospace" readonly />
        <button class="btn btn-outline-secondary" @click="copiarCodigo">Copiar</button>
      </div>
      <small class="text-muted">Comparte este código. Por cada amigo que se registre ganarás 10 puntos.</small>
    </div>

    <!-- Editar perfil -->
    <h2 class="h5 mt-4">Editar perfil</h2>
    <form class="mb-3" @submit.prevent="guardarPerfil">
      <div class="mb-2">
        <label class="form-label">Nombre</label>
        <input v-model="nombre" class="form-control" required />
      </div>
      <div v-if="cuenta?.rol === 'profesional'" class="mb-2">
        <label class="form-label">Especialidad</label>
        <input v-model="especialidad" class="form-control" placeholder="Ej. Cardiología" />
      </div>
      <button class="btn btn-dark">Guardar cambios</button>
    </form>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";

const roles = ref({});
const formulario = ref({
  nombre: "",
  email: "",
  password: "",
  rol: "",
  fecha_nacimiento: "",
  codigo_referido: "",
  especialidad: "",
});
const fotoTarjeta = ref(null);
const mensaje = ref("");
const error = ref("");
const enviando = ref(false);

// Solo se muestran en el formulario los roles de registro público.
const rolesPublicos = computed(() =>
  Object.entries(roles.value)
    .filter(([, datos]) => datos.registro_publico)
    .map(([clave, datos]) => ({ clave, etiqueta: datos.etiqueta })),
);

const esProfesional = computed(() => formulario.value.rol === "profesional");

onMounted(async () => {
  try {
    const r = await fetch("/api/config", { credentials: "include" });
    const datos = await r.json();
    roles.value = datos.roles || {};
    if (rolesPublicos.value.length) formulario.value.rol = rolesPublicos.value[0].clave;
  } catch (e) {
    error.value = e.message;
  }
});

function onFoto(e) {
  fotoTarjeta.value = e.target.files[0] || null;
}

async function registrar() {
  mensaje.value = "";
  error.value = "";
  enviando.value = true;
  try {
    // Usar multipart/form-data cuando hay foto, JSON si no
    let respuesta;
    if (esProfesional.value && fotoTarjeta.value) {
      const form = new FormData();
      Object.entries(formulario.value).forEach(([k, v]) => { if (v) form.append(k, v); });
      form.append("foto_documento", fotoTarjeta.value);
      const r = await fetch("/api/auth/registro", { method: "POST", credentials: "include", body: form });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(datos.error || `Error ${r.status}`);
      respuesta = datos;
    } else {
      const r = await fetch("/api/auth/registro", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formulario.value),
      });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(datos.error || `Error ${r.status}`);
      respuesta = datos;
    }
    mensaje.value = respuesta.mensaje || "Registro exitoso.";
    formulario.value.password = "";
  } catch (e) {
    error.value = e.message;
  } finally {
    enviando.value = false;
  }
}
</script>

<template>
  <div class="col-md-6">
    <h1 class="h3 mb-3">Registro</h1>
    <form @submit.prevent="registrar" enctype="multipart/form-data">
      <div class="mb-3">
        <label class="form-label" for="nombre">Nombre completo</label>
        <input id="nombre" v-model="formulario.nombre" class="form-control" required />
      </div>
      <div class="mb-3">
        <label class="form-label" for="email">Correo electrónico</label>
        <input id="email" v-model="formulario.email" type="email" class="form-control" autocomplete="email" required />
      </div>
      <div class="mb-3">
        <label class="form-label" for="fecha_nacimiento">Fecha de nacimiento</label>
        <input id="fecha_nacimiento" v-model="formulario.fecha_nacimiento" type="date" class="form-control" required />
      </div>
      <div class="mb-3">
        <label class="form-label" for="password">Contraseña</label>
        <input id="password" v-model="formulario.password" type="password" class="form-control" autocomplete="new-password" required minlength="6" />
      </div>
      <div class="mb-3">
        <label class="form-label" for="rol">Tipo de cuenta</label>
        <select id="rol" v-model="formulario.rol" class="form-select" required>
          <option value="">— Seleccione —</option>
          <option v-for="rol in rolesPublicos" :key="rol.clave" :value="rol.clave">{{ rol.etiqueta }}</option>
        </select>
      </div>

      <!-- Campos solo para profesionales -->
      <div v-if="esProfesional">
        <div class="mb-3">
          <label class="form-label" for="especialidad">Especialidad médica</label>
          <input id="especialidad" v-model="formulario.especialidad" class="form-control" placeholder="Ej. Cardiología" />
        </div>
        <div class="mb-3">
          <label class="form-label" for="foto">
            Foto de tarjeta profesional
            <span class="text-danger">*</span>
          </label>
          <input id="foto" type="file" class="form-control" accept="image/*" @change="onFoto" required />
          <div class="form-text">
            Use una imagen de ejemplo o generada. <strong>No suba documentos reales.</strong>
          </div>
        </div>
        <div class="alert alert-info py-2 small mb-3">
          Tu cuenta quedará <strong>pendiente de aprobación</strong> hasta que un administrador valide tus credenciales.
          Recibirás un correo cuando tu cuenta sea activada.
        </div>
      </div>

      <!-- Código de referido (opcional) -->
      <div class="mb-3">
        <label class="form-label" for="ref">Código de referido (opcional)</label>
        <input id="ref" v-model="formulario.codigo_referido" class="form-control" placeholder="Si alguien te invitó" />
      </div>

      <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
      <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
      <button class="btn btn-dark" :disabled="enviando">
        {{ enviando ? "Registrando…" : "Registrarse" }}
      </button>
    </form>
  </div>
</template>

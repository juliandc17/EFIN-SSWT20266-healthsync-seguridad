<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const transferencias = ref([]);
const destinatarioEmail = ref("");
const cantidad = ref("");
const descripcion = ref("");
const creditos = ref(null);
const error = ref("");
const mensaje = ref("");
const canjeando = ref(false);
const puntosDisp = ref(0);

onMounted(async () => {
  try {
    const [cuenta, histTrans] = await Promise.all([
      api(`/cuentas/${sesion.usuario.id}`),
      api("/hs/transferencias"),
    ]);
    creditos.value = cuenta.cuenta.creditos ?? 0;
    puntosDisp.value = cuenta.cuenta.puntos_referido ?? 0;
    // Backend devuelve {enviadas, recibidas} — las combinamos y normalizamos
    const env = (histTrans.enviadas || []).map(t => ({
      id: t.id,
      tipo: "enviado",
      con: t.destino,
      cantidad: t.monto,
      descripcion: t.concepto,
      creada_en: t.creado_en,
    }));
    const rec = (histTrans.recibidas || []).map(t => ({
      id: t.id,
      tipo: "recibido",
      con: t.origen,
      cantidad: t.monto,
      descripcion: t.concepto,
      creada_en: t.creado_en,
    }));
    transferencias.value = [...env, ...rec].sort(
      (a, b) => new Date(b.creada_en) - new Date(a.creada_en)
    );
  } catch (e) {
    error.value = e.message;
  }
});

async function transferir() {
  error.value = "";
  mensaje.value = "";
  try {
    const r = await api("/hs/transferencias", {
      metodo: "POST",
      cuerpo: {
        email_destino: destinatarioEmail.value,
        monto: parseFloat(cantidad.value),
        concepto: descripcion.value || "Transferencia de créditos",
      },
    });
    // Recargar saldo y historial tras transferencia exitosa
    const saldo = await api("/hs/transferencias");
    creditos.value = saldo.saldo ?? creditos.value - parseFloat(cantidad.value);
    const env = (saldo.enviadas || []).map(t => ({ id: t.id, tipo: "enviado", con: t.destino, cantidad: t.monto, descripcion: t.concepto, creada_en: t.creado_en }));
    const rec = (saldo.recibidas || []).map(t => ({ id: t.id, tipo: "recibido", con: t.origen, cantidad: t.monto, descripcion: t.concepto, creada_en: t.creado_en }));
    transferencias.value = [...env, ...rec].sort((a, b) => new Date(b.creada_en) - new Date(a.creada_en));
    destinatarioEmail.value = "";
    cantidad.value = "";
    descripcion.value = "";
    mensaje.value = r.mensaje || "Transferencia realizada correctamente.";
  } catch (e) {
    error.value = e.message;
  }
}

async function canjearPuntos() {
  error.value = "";
  mensaje.value = "";
  canjeando.value = true;
  try {
    const r = await api("/hs/referidos/canjear", { metodo: "POST", cuerpo: {} });
    puntosDisp.value = r.puntos_restantes;
    creditos.value = r.creditos_ahora;
    mensaje.value = `¡Canjeaste ${r.puntos_canjeados} puntos por ${r.creditos_ganados} créditos!`;
  } catch (e) {
    error.value = e.message;
  } finally {
    canjeando.value = false;
  }
}
</script>

<template>
  <div class="col-lg-8">
    <h1 class="h3 mb-4">Créditos y transferencias</h1>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

    <!-- Resumen de saldo -->
    <div class="row g-3 mb-4">
      <div class="col-md-6">
        <div class="card text-center">
          <div class="card-body">
            <div class="display-5 fw-bold">{{ creditos ?? "—" }}</div>
            <div class="text-muted">Créditos disponibles</div>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card text-center">
          <div class="card-body">
            <div class="display-5 fw-bold">{{ puntosDisp }}</div>
            <div class="text-muted">Puntos de referidos</div>
            <button
              v-if="puntosDisp >= 10"
              class="btn btn-sm btn-outline-dark mt-2"
              :disabled="canjeando"
              @click="canjearPuntos"
            >
              Canjear 10 pts → 1 crédito
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Formulario de transferencia -->
    <div class="card mb-4">
      <div class="card-header fw-semibold">Transferir créditos</div>
      <div class="card-body">
        <form class="row g-2" @submit.prevent="transferir">
          <div class="col-md-5">
            <input
              v-model="destinatarioEmail"
              type="email"
              class="form-control"
              placeholder="Email del destinatario"
              required
            />
          </div>
          <div class="col-md-2">
            <input v-model="cantidad" type="number" min="1" class="form-control" placeholder="Cantidad" required />
          </div>
          <div class="col-md-3">
            <input v-model="descripcion" class="form-control" placeholder="Descripción (opcional)" />
          </div>
          <div class="col-md-2">
            <button class="btn btn-dark w-100">Transferir</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Historial -->
    <h2 class="h5">Historial de transferencias</h2>
    <div v-if="transferencias.length === 0" class="text-muted">Sin transferencias aún.</div>
    <table v-else class="table table-sm table-bordered mt-2">
      <thead class="table-dark">
        <tr>
          <th>Tipo</th>
          <th>Con</th>
          <th>Cantidad</th>
          <th>Descripción</th>
          <th>Fecha</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="t in transferencias" :key="t.tipo + t.id">
          <td>
            <span :class="`badge ${t.tipo === 'enviado' ? 'bg-danger' : 'bg-success'}`">
              {{ t.tipo === 'enviado' ? 'Enviado' : 'Recibido' }}
            </span>
          </td>
          <td>{{ t.con }}</td>
          <td>{{ t.cantidad }}</td>
          <td>{{ t.descripcion }}</td>
          <td>{{ new Date(t.creada_en).toLocaleDateString() }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
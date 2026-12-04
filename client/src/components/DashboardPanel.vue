<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { tallerMecanicoFacade } from '@/facades/TallerMecanicoFacade'
import type { Role, User, Workshop } from '@/types'

const props = defineProps<{ user: User }>()
const emit = defineEmits<{
  notice: [kind: 'success' | 'error', text: string]
  navigate: [view: 'my-vehicles']
}>()
const workshops = ref<Workshop[]>([])
const selectedId = ref('')
const busy = ref(false)
const customerForm = reactive({ name: '', phone: '', email: '' })
const activation = ref<{ name: string; code: string; expiresAt: string } | null>(null)
const activeWorkshop = computed(() => workshops.value.find((workshop) => workshop.id === selectedId.value))
const canRegisterCustomers = computed(() => ['admin', 'reception'].includes(activeWorkshop.value?.role ?? ''))
const isCustomer = computed(() => activeWorkshop.value?.role === 'customer')
const firstName = computed(() => props.user.full_name.trim().split(/\s+/)[0] || 'cliente')
const roleNames: Record<Role, string> = {
  admin: 'Administrador',
  reception: 'Recepcionista',
  service_advisor: 'Asesor de servicio',
  technician: 'Técnico',
  mechanic: 'Mecánico',
  customer: 'Cliente',
  system: 'Sistema',
}

function roleLabel(role: Role): string {
  return roleNames[role]
}

async function loadWorkshops() {
  try {
    workshops.value = await tallerMecanicoFacade.listWorkshops()
    selectedId.value = workshops.value.find((item) => item.is_active)?.id ?? workshops.value[0]?.id ?? ''
  } catch (error) { emit('notice', 'error', error instanceof Error ? error.message : 'No se pudieron cargar los talleres.') }
}

async function addCustomer() {
  if (!selectedId.value) return
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.registerCustomer(selectedId.value, { fullName: customerForm.name, phone: customerForm.phone, email: customerForm.email })
    if (result.activation_code && result.expires_at) {
      activation.value = { name: result.full_name, code: result.activation_code, expiresAt: result.expires_at }
    }
    customerForm.name = ''; customerForm.phone = ''; customerForm.email = ''
    emit('notice', 'success', activation.value ? 'Cliente y cuenta creados. Comparte su código de activación.' : result.message)
  } catch (error) { emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo registrar el cliente.') } finally { busy.value = false }
}

async function copyActivationCode() {
  if (!activation.value) return
  try {
    await navigator.clipboard.writeText(activation.value.code)
    emit('notice', 'success', 'Código copiado. Compártelo directamente con el cliente.')
  } catch { emit('notice', 'error', 'No se pudo copiar automáticamente. Selecciona y copia el código mostrado.') }
}

onMounted(loadWorkshops)
</script>

<template>
  <main class="dashboard" :class="{ 'customer-dashboard': isCustomer }">
    <section class="dashboard-title" :class="{ 'customer-dashboard-title': isCustomer }"><p class="eyebrow">{{ isCustomer ? 'TU ESPACIO DE CLIENTE' : 'PANEL DE CONTROL' }}</p><h1>{{ isCustomer ? `Hola, ${firstName}.` : `Buenos días, ${firstName}.` }}</h1><p>{{ isCustomer ? 'Todo lo importante para cuidar tu vehículo, en un solo lugar.' : 'Selecciona un taller para trabajar de manera aislada y segura.' }}</p></section>
    <section class="workshop-strip" aria-label="Talleres disponibles">
      <button v-for="workshop in workshops" :key="workshop.id" class="workshop-chip" :class="{ selected: selectedId === workshop.id }" @click="selectedId = workshop.id"><span class="dot" :class="{ off: !workshop.is_active }"></span><b>{{ workshop.name }}</b><small>{{ roleLabel(workshop.role) }}</small></button>
    </section>
    <section v-if="activeWorkshop && isCustomer" class="customer-home">
      <article class="customer-hero">
        <div class="customer-hero-copy">
          <p class="customer-hero-kicker"><span class="customer-hero-pulse"></span> BIENVENIDO A {{ activeWorkshop.name }}</p>
          <h2>Tu camino,<br /><em>en buenas manos.</em></h2>
          <p class="customer-hero-description">Consulta tus vehículos y mantén a la vista la información de tu taller.</p>
          <div class="customer-workshop-status"><span class="dot" :class="{ off: !activeWorkshop.is_active }"></span>{{ activeWorkshop.is_active ? 'Tu taller está activo' : 'Taller temporalmente inactivo' }}</div>
          <button v-if="activeWorkshop.is_active" class="customer-cta" type="button" @click="emit('navigate', 'my-vehicles')"><span aria-hidden="true">▤</span> Mis vehículos <span class="customer-cta-arrow" aria-hidden="true">↗</span></button>
        </div>
        <div class="customer-hero-art" aria-hidden="true">
          <span class="customer-art-orbit customer-art-orbit-one"></span><span class="customer-art-orbit customer-art-orbit-two"></span>
          <svg class="customer-car-illustration" viewBox="0 0 360 210" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M52 135.5 70 92c4-10 13-16 24-18l51-9 35-37c7-7 17-11 27-11h39c13 0 25 7 31 18l31 54 19 10c10 5 16 15 16 26v36c0 8-6 14-14 14h-14" stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="m99 73 17 62h183l-36-90c-3-7-10-12-18-12h-32c-6 0-12 2-16 7l-31 33-67 10Z" stroke="currentColor" stroke-width="5" stroke-linejoin="round"/>
            <path d="M55 136h-21c-8 0-14 6-14 14v15c0 8 6 14 14 14h22m281-43h-38m-131 0h-89" stroke="currentColor" stroke-width="6" stroke-linecap="round"/>
            <circle cx="91" cy="178" r="24" fill="#12394a" stroke="#e3b85d" stroke-width="6"/><circle cx="91" cy="178" r="7" fill="#e3b85d"/>
            <circle cx="287" cy="178" r="24" fill="#12394a" stroke="#e3b85d" stroke-width="6"/><circle cx="287" cy="178" r="7" fill="#e3b85d"/>
            <path d="M146 65h32m26-27h25m33 1 12 23" stroke="#e3b85d" stroke-width="5" stroke-linecap="round"/>
          </svg>
          <span class="customer-art-caption">ATENCIÓN CONFIABLE · SERVICIO CERCANO</span>
        </div>
      </article>
      <div class="customer-info-grid">
        <article class="customer-info-card"><span class="customer-info-icon" aria-hidden="true">01</span><p class="eyebrow">TU HISTORIAL</p><h3>Todo sobre tus vehículos</h3><p>Consulta la información de los autos que has registrado con este taller.</p><button type="button" class="customer-text-link" @click="emit('navigate', 'my-vehicles')">Abrir mis vehículos <span aria-hidden="true">→</span></button></article>
        <article class="customer-info-card customer-security-card"><span class="customer-info-icon" aria-hidden="true">✓</span><p class="eyebrow">TU CUENTA</p><h3>Acceso protegido</h3><p>Tu información se mantiene dentro de tu cuenta y del taller que te brinda servicio.</p><div class="customer-security-label"><span></span> Sesión segura</div></article>
      </div>
    </section>
    <section v-else-if="activeWorkshop && canRegisterCustomers" class="workspace-grid">
      <article class="overview-card"><p class="eyebrow">TALLER ACTIVO</p><h2>{{ activeWorkshop.name }}</h2><div class="status-line"><span class="dot" :class="{ off: !activeWorkshop.is_active }"></span>{{ activeWorkshop.is_active ? 'Taller activo y autorizado' : 'Taller inactivo' }}</div><p>Tu rol actual: <strong>{{ roleLabel(activeWorkshop.role) }}</strong></p><div class="role-note">Puedes registrar clientes desde recepción.</div></article>
      <article class="form-card"><h2>Registrar cliente</h2><p>Se requieren nombre completo y dos medios de contacto.</p><form v-if="activeWorkshop.is_active" @submit.prevent="addCustomer"><label>Nombre completo<input v-model.trim="customerForm.name" required minlength="5" pattern="[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]+" placeholder="Nombre y apellidos" /><small>Escribe al menos nombre y apellido.</small></label><div class="field-grid"><label>Teléfono<input v-model.trim="customerForm.phone" required minlength="10" maxlength="25" inputmode="tel" placeholder="55 0000 0000" /><small>10 a 15 dígitos.</small></label><label>Correo electrónico<input v-model.trim="customerForm.email" type="email" required placeholder="cliente@email.com" /><small>Segundo medio de contacto.</small></label></div><label class="confirm-check"><input type="checkbox" required /> Confirmo que deseo crear este registro de cliente.</label><button class="primary" :disabled="busy">{{ busy ? 'Guardando…' : 'Registrar cliente' }}</button></form><p v-else class="empty-state">Este taller está inactivo y no puede recibir nuevos clientes.</p></article>
    </section>
    <section v-else-if="activeWorkshop" class="workspace-grid">
      <article class="overview-card"><p class="eyebrow">TALLER ACTIVO</p><h2>{{ activeWorkshop.name }}</h2><div class="status-line"><span class="dot" :class="{ off: !activeWorkshop.is_active }"></span>{{ activeWorkshop.is_active ? 'Taller activo y autorizado' : 'Taller inactivo' }}</div><p>Tu rol actual: <strong>{{ roleLabel(activeWorkshop.role) }}</strong></p><div class="role-note">Tu inicio está habilitado. Las opciones de trabajo dependen de los permisos asignados a tu rol.</div></article>
      <article class="form-card dashboard-access-card"><p class="eyebrow">ESPACIO DE TRABAJO</p><h2>{{ roleLabel(activeWorkshop.role) }}</h2><p>Selecciona una opción disponible en el menú lateral para continuar con tus actividades.</p></article>
    </section>
    <div v-if="activation" class="modal-backdrop" role="presentation" @click.self="activation = null"><section class="modal-card activation-modal" role="dialog" aria-modal="true" aria-labelledby="customer-activation-title"><div class="modal-heading"><div><p class="eyebrow">CUENTA DE CLIENTE CREADA</p><h2 id="customer-activation-title">Entrega el código de activación</h2></div><button type="button" class="modal-close" aria-label="Cerrar ventana" @click="activation = null">×</button></div><p>La cuenta de <strong>{{ activation.name }}</strong> ya tiene el rol Cliente. Comparte este código por un canal confiable; el cliente lo usará para definir su contraseña.</p><label>Código de un solo uso<input :value="activation.code" readonly autocomplete="off" @focus="($event.target as HTMLInputElement).select()" /></label><p class="modal-note">Vence el {{ new Date(activation.expiresAt).toLocaleString() }}. Se guarda únicamente su hash; si se pierde, administración o recepción puede generar otro.</p><div class="modal-actions"><button type="button" class="secondary" @click="activation = null">Cerrar</button><button type="button" class="primary" @click="copyActivationCode">Copiar código</button></div></section></div>
  </main>
</template>

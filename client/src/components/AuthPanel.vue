<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { User, WorkshopAddress } from '@/types'
import { tallerMecanicoFacade } from '@/facades/TallerMecanicoFacade'
import WorkshopAddressFields from '@/components/WorkshopAddressFields.vue'
import PatternGrid from '@/components/PatternGrid.vue'

const emit = defineEmits<{ authenticated: [user: User]; notice: [kind: 'success' | 'error', text: string] }>()
const mode = ref<'login' | 'register' | 'activate'>('login')
const busy = ref(false)
const loginStage = ref<'credentials' | 'pattern-enrollment' | 'pattern-verification'>('credentials')
const challenge = ref<{ id: string; expiresIn: number } | null>(null)
const patternInput = ref('')
const firstPattern = ref('')
const patternStep = ref<1 | 2>(1)
const login = reactive({ email: '', password: '', phone: '' })
const emptyAddress = (): WorkshopAddress => ({ state: '', municipality: '', locality: '', colony: '', postal_code: '' })
const register = reactive({ fullName: '', workshopName: '', workshopTaxId: '', email: '', password: '', confirmation: '', phone: '', address: emptyAddress() })
const customerActivation = reactive({ activationCode: '', email: '', password: '', confirmation: '' })
const registerStep = computed(() => {
  if (!register.fullName.trim() || !register.workshopName.trim() || !register.workshopTaxId.trim()) return 1
  return Object.values(register.address).every((value) => value.trim()) ? 3 : 2
})

async function submitLogin() {
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.signIn(login.email, login.password)
    if (result.challenge_id) {
      challenge.value = { id: result.challenge_id, expiresIn: result.expires_in ?? 300 }
      loginStage.value = result.requires_pattern_enrollment ? 'pattern-enrollment' : 'pattern-verification'
      patternStep.value = 1
      emit('notice', 'success', result.requires_pattern_enrollment ? 'Define tu patrón personal para completar la configuración del acceso.' : 'Dibuja tu patrón para continuar.')
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo iniciar sesión.')
  } finally { busy.value = false }
}

function switchMode(next: 'login' | 'register' | 'activate') {
  mode.value = next
  loginStage.value = 'credentials'
  challenge.value = null
  patternInput.value = ''
  firstPattern.value = ''
  patternStep.value = 1
}

function backToCredentials() {
  loginStage.value = 'credentials'
  challenge.value = null
  patternInput.value = ''
  firstPattern.value = ''
  patternStep.value = 1
}

async function authenticateWithPattern(enroll: boolean, confirmation?: string) {
  if (!challenge.value) return
  busy.value = true
  try {
    const user = enroll
      ? await tallerMecanicoFacade.enrollPattern(challenge.value.id, firstPattern.value, confirmation ?? '')
      : await tallerMecanicoFacade.verifyPattern(challenge.value.id, patternInput.value)
    emit('authenticated', user)
    emit('notice', 'success', enroll ? 'Patrón configurado. Bienvenido, ' + user.full_name + '.' : `Bienvenido, ${user.full_name}.`)
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo verificar el patrón.')
    if (enroll) {
      firstPattern.value = ''
      patternInput.value = ''
      patternStep.value = 1
    } else patternInput.value = ''
  } finally { busy.value = false }
}

async function advancePatternEnrollment() {
  if (patternInput.value.length < 6) {
    emit('notice', 'error', 'El patrón debe conectar al menos 6 puntos distintos.')
    return
  }
  if (patternStep.value === 1) {
    firstPattern.value = patternInput.value
    patternInput.value = ''
    patternStep.value = 2
    return
  }
  if (patternInput.value !== firstPattern.value) {
    emit('notice', 'error', 'Los patrones no coinciden. Inténtalo otra vez.')
    firstPattern.value = ''
    patternInput.value = ''
    patternStep.value = 1
    return
  }
  await authenticateWithPattern(true, patternInput.value)
}

function showRecoveryPlaceholder() {
  emit('notice', 'success', 'La recuperación de contraseña estará disponible próximamente.')
}

async function submitRegister() {
  if (register.password !== register.confirmation) {
    emit('notice', 'error', 'Las contraseñas no coinciden.')
    return
  }
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.createAccount(register.fullName, register.email, register.password, register.phone, register.workshopName, register.workshopTaxId, register.address)
    if (result.challenge_id) {
      mode.value = 'login'
      login.email = register.email
      challenge.value = { id: result.challenge_id, expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'pattern-enrollment'
      patternStep.value = 1
      emit('notice', 'success', 'Cuenta y taller creados. Define un patrón para terminar el acceso.')
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo crear la cuenta.')
  } finally { busy.value = false }
}

async function submitCustomerActivation() {
  if (customerActivation.password !== customerActivation.confirmation) {
    emit('notice', 'error', 'Las contraseñas no coinciden.')
    return
  }
  busy.value = true
  try {
    login.email = customerActivation.email
    const result = await tallerMecanicoFacade.activateCustomerAccount(customerActivation.email, customerActivation.password, customerActivation.activationCode)
    if (result.challenge_id) {
      mode.value = 'login'
      challenge.value = { id: result.challenge_id, expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'pattern-enrollment'
      patternStep.value = 1
      customerActivation.activationCode = ''
      customerActivation.password = ''
      customerActivation.confirmation = ''
      emit('notice', 'success', 'Contraseña creada. Define tu patrón personal para completar el acceso.')
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo activar el acceso de cliente.')
  } finally { busy.value = false }
}

</script>

<template>
  <main class="auth-layout">
    <section class="brand-panel">
      <div class="brand-mark">TM</div>
      <p class="eyebrow">OPERACIÓN INTELIGENTE</p>
      <h1>Tu taller,<br><em>en orden.</em></h1>
      <p class="brand-copy">Gestiona cada negocio desde una sesión segura. Recepción, equipo y clientes siempre en su lugar.</p>
      <div class="security-note"><span>⌁</span> Contraseñas protegidas con Argon2id</div>
    </section>
    <section class="auth-card-wrap">
      <div class="auth-card">
        <div class="tab-list" role="tablist">
          <button :class="{ active: mode === 'login' }" @click="switchMode('login')">Iniciar sesión</button>
          <button :class="{ active: mode === 'register' }" @click="switchMode('register')">Registrar taller</button>
          <button :class="{ active: mode === 'activate' }" @click="switchMode('activate')">Activar acceso</button>
        </div>
        <form v-if="mode === 'login' && loginStage === 'credentials'" @submit.prevent="submitLogin">
          <h2>Qué gusto verte</h2><p>Ingresa a tu espacio de trabajo.</p>
          <label>Correo electrónico<input v-model.trim="login.email" type="email" autocomplete="email" required placeholder="nombre@taller.com" /></label>
          <label>Contraseña<input v-model="login.password" type="password" autocomplete="current-password" required placeholder="Tu contraseña" /></label>
          <div class="login-support"><button type="button" class="recovery-link" @click="showRecoveryPlaceholder">¿Olvidaste tu contraseña?</button></div>
          <button class="primary" :disabled="busy">{{ busy ? 'Validando…' : 'Entrar al sistema' }}</button>
        </form>
        <form v-else-if="mode === 'login' && loginStage === 'pattern-verification'" class="pattern-auth-form" @submit.prevent="authenticateWithPattern(false)">
          <div class="otp-heading"><span class="otp-icon" aria-hidden="true">⌘</span><div><p class="eyebrow">VERIFICACIÓN DE ACCESO · PASO 2</p><h2>Dibuja tu patrón</h2></div></div>
          <p>Conecta los mismos puntos que elegiste al configurar tu cuenta.</p>
          <PatternGrid v-model="patternInput" />
          <p class="auth-help">Tienes hasta 3 intentos; después, el acceso se bloquea durante 15 minutos.</p>
          <div class="otp-expiry"><span aria-hidden="true">◷</span>Este reto vence en {{ Math.ceil((challenge?.expiresIn ?? 300) / 60) }} minutos.</div>
          <button class="primary" :disabled="busy || patternInput.length < 6">{{ busy ? 'Verificando…' : 'Verificar y entrar' }}</button>
          <button class="recovery-link otp-back" type="button" :disabled="busy" @click="backToCredentials">Usar otra cuenta</button>
        </form>
        <form v-else-if="mode === 'login' && loginStage === 'pattern-enrollment'" class="pattern-auth-form" @submit.prevent="advancePatternEnrollment">
          <div class="otp-heading"><span class="otp-icon" aria-hidden="true">✦</span><div><p class="eyebrow">CONFIGURA TU ACCESO · PASO {{ patternStep }} DE 2</p><h2>{{ patternStep === 1 ? 'Crea tu patrón' : 'Confirma tu patrón' }}</h2></div></div>
          <p>{{ patternStep === 1 ? 'Conecta al menos 6 puntos distintos en el orden que recordarás.' : 'Dibuja otra vez la misma secuencia para guardarla.' }}</p>
          <PatternGrid v-model="patternInput" />
          <div class="otp-assurance"><span aria-hidden="true">✓</span><p>El patrón se almacena protegido en el servidor. Si lo olvidas, administración deberá restablecerlo.</p></div>
          <button class="primary" :disabled="busy || patternInput.length < 6">{{ busy ? 'Guardando…' : patternStep === 1 ? 'Continuar' : 'Guardar patrón y entrar' }}</button>
          <button class="recovery-link otp-back" type="button" :disabled="busy" @click="backToCredentials">Volver al inicio de sesión</button>
        </form>
        <form v-else-if="mode === 'activate'" @submit.prevent="submitCustomerActivation">
          <div class="otp-heading"><span class="otp-icon" aria-hidden="true">✦</span><div><p class="eyebrow">ACCESO DE CLIENTE</p><h2>Activa tu cuenta</h2></div></div>
          <p>La recepción ya creó tu cuenta. Usa el código que te entregó el taller y define tu contraseña.</p>
          <label>Correo electrónico<input v-model.trim="customerActivation.email" type="email" autocomplete="email" required placeholder="El correo registrado por el taller" /></label>
          <label>Código de activación<input v-model.trim="customerActivation.activationCode" required minlength="32" maxlength="128" autocomplete="one-time-code" placeholder="Código de un solo uso" /><small>Es personal, vence en 48 horas y solo puede utilizarse una vez.</small></label>
          <div class="field-grid"><label>Contraseña<input v-model="customerActivation.password" type="password" autocomplete="new-password" required minlength="12" placeholder="12 caracteres mínimo" /><small>Incluye mayúscula, minúscula y número.</small></label><label>Confirmar contraseña<input v-model="customerActivation.confirmation" type="password" autocomplete="new-password" required placeholder="Repite tu contraseña" /></label></div>
          <p class="auth-help">Después de guardar tu contraseña, crearás un patrón para completar el acceso.</p>
          <button class="primary" :disabled="busy">{{ busy ? 'Activando…' : 'Definir contraseña y continuar' }}</button>
        </form>
        <form v-else @submit.prevent="submitRegister">
            <h2>Abre tu operación</h2><p>Crea tu cuenta y el primer taller.</p>
            <div class="creation-progress" aria-label="Progreso de creación de cuenta y taller"><div :class="{ current: registerStep === 1, complete: registerStep > 1 }"><span>1</span><small>Cuenta y taller</small></div><i></i><div :class="{ current: registerStep === 2, complete: registerStep > 2 }"><span>2</span><small>Ubicación</small></div><i></i><div :class="{ current: registerStep === 3 }"><span>3</span><small>Confirmar</small></div></div>
            <div class="field-grid"><label>Tu nombre<input v-model.trim="register.fullName" required minlength="3" placeholder="Nombre completo" /></label><label>Nombre del taller<input v-model.trim="register.workshopName" required minlength="3" placeholder="Taller del Norte" /></label></div>
            <label>RFC del taller<input v-model.trim="register.workshopTaxId" required minlength="12" maxlength="13" pattern="[A-Za-zÑñ&]{3,4}[0-9]{6}[A-Za-z0-9]{3}" placeholder="ABC010203AB1" style="text-transform: uppercase" /><small>12 o 13 caracteres; se convertirá a mayúsculas.</small></label>
            <WorkshopAddressFields v-model="register.address" :locality-optional="true" @notice="(kind, text) => emit('notice', kind, text)" />
            <label>Teléfono de contacto<input v-model.trim="register.phone" type="tel" autocomplete="tel" inputmode="tel" required minlength="10" maxlength="25" placeholder="521234567890" /><small>En México puedes escribir 10 dígitos.</small></label>
            <label>Correo electrónico<input v-model.trim="register.email" type="email" autocomplete="email" required placeholder="nombre@taller.com" /></label>
            <div class="field-grid"><label>Contraseña<input v-model="register.password" type="password" autocomplete="new-password" required minlength="12" placeholder="12 caracteres mínimo" /></label><label>Confirmar contraseña<input v-model="register.confirmation" type="password" autocomplete="new-password" required placeholder="Repite tu contraseña" /></label></div>
            <button class="primary" :disabled="busy">{{ busy ? 'Creando…' : 'Crear cuenta y taller' }}</button>
        </form>
      </div>
    </section>
  </main>
</template>

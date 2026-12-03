<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { User, WorkshopAddress } from '@/types'
import { tallerMecanicoFacade } from '@/facades/TallerMecanicoFacade'
import WorkshopAddressFields from '@/components/WorkshopAddressFields.vue'

const emit = defineEmits<{ authenticated: [user: User]; notice: [kind: 'success' | 'error', text: string] }>()
const mode = ref<'login' | 'register'>('login')
const registerKind = ref<'workshop' | 'customer'>('workshop')
const busy = ref(false)
const loginStage = ref<'credentials' | 'enrollment' | 'otp'>('credentials')
const challenge = ref<{ id: string; phone: string; expiresIn: number } | null>(null)
const otpCode = ref('')
const login = reactive({ email: '', password: '', phone: '' })
const emptyAddress = (): WorkshopAddress => ({ state: '', municipality: '', locality: '', colony: '', postal_code: '' })
const register = reactive({ fullName: '', workshopName: '', workshopTaxId: '', email: '', password: '', confirmation: '', phone: '', address: emptyAddress() })
const customerRegister = reactive({ fullName: '', invitationCode: '', email: '', password: '', confirmation: '' })
const registerStep = computed(() => {
  if (!register.fullName.trim() || !register.workshopName.trim() || !register.workshopTaxId.trim()) return 1
  return Object.values(register.address).every((value) => value.trim()) ? 3 : 2
})

async function submitLogin() {
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.signIn(login.email, login.password)
    if (result.requires_phone_enrollment) {
      loginStage.value = 'enrollment'
      emit('notice', 'success', 'Antes de continuar, verifica el teléfono que recibirá tus códigos de acceso.')
    } else if (result.challenge_id) {
      challenge.value = { id: result.challenge_id, phone: result.masked_phone ?? 'tu WhatsApp', expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'otp'
      emit('notice', 'success', `Enviamos un código temporal a ${challenge.value.phone}.`)
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo iniciar sesión.')
  } finally { busy.value = false }
}

async function submitPhoneEnrollment() {
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.enrollWhatsapp(login.email, login.password, login.phone)
    if (result.challenge_id) {
      challenge.value = { id: result.challenge_id, phone: result.masked_phone ?? 'tu WhatsApp', expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'otp'
      emit('notice', 'success', `Enviamos un código temporal a ${challenge.value.phone}.`)
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo enviar el código.')
  } finally { busy.value = false }
}

async function submitOtp() {
  if (!challenge.value) return
  busy.value = true
  try {
    const user = await tallerMecanicoFacade.verifyWhatsapp(challenge.value.id, otpCode.value)
    emit('authenticated', user)
    emit('notice', 'success', `Bienvenido, ${user.full_name}.`)
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo verificar el código.')
  } finally { busy.value = false }
}

async function resendOtp() {
  if (!challenge.value) return
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.resendWhatsapp(challenge.value.id)
    if (result.challenge_id) {
      challenge.value = { id: result.challenge_id, phone: result.masked_phone ?? challenge.value.phone, expiresIn: result.expires_in ?? 300 }
      otpCode.value = ''
      emit('notice', 'success', `Enviamos un nuevo código a ${challenge.value.phone}.`)
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo reenviar el código.')
  } finally { busy.value = false }
}

function switchMode(next: 'login' | 'register') {
  mode.value = next
  loginStage.value = 'credentials'
  challenge.value = null
  otpCode.value = ''
}

function backToCredentials() {
  loginStage.value = 'credentials'
  challenge.value = null
  otpCode.value = ''
}

function sanitizeOtp(event: Event) {
  const input = event.target as HTMLInputElement
  const digits = input.value.replace(/\D/g, '').slice(0, 6)
  if (digits !== otpCode.value) {
    otpCode.value = digits
    input.value = digits
  }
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
      challenge.value = { id: result.challenge_id, phone: result.masked_phone ?? 'tu WhatsApp', expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'otp'
      emit('notice', 'success', 'Cuenta y taller creados. Verifica el código de WhatsApp para terminar el acceso.')
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo crear la cuenta.')
  } finally { busy.value = false }
}

async function submitCustomerRegister() {
  if (customerRegister.password !== customerRegister.confirmation) {
    emit('notice', 'error', 'Las contraseñas no coinciden.')
    return
  }
  busy.value = true
  try {
    const result = await tallerMecanicoFacade.createCustomerAccount(customerRegister.fullName, customerRegister.email, customerRegister.password, customerRegister.invitationCode)
    if (result.challenge_id) {
      mode.value = 'login'
      challenge.value = { id: result.challenge_id, phone: result.masked_phone ?? 'el teléfono registrado en el taller', expiresIn: result.expires_in ?? 300 }
      loginStage.value = 'otp'
      emit('notice', 'success', 'Acceso de cliente creado. Verifica el código enviado al teléfono de tu ficha.')
    }
  } catch (error) {
    emit('notice', 'error', error instanceof Error ? error.message : 'No se pudo crear el acceso de cliente.')
  } finally { busy.value = false }
}

async function submitRegistration() {
  if (registerKind.value === 'customer') await submitCustomerRegister()
  else await submitRegister()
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
          <button :class="{ active: mode === 'register' }" @click="switchMode('register')">Crear cuenta</button>
        </div>
        <form v-if="mode === 'login' && loginStage === 'credentials'" @submit.prevent="submitLogin">
          <h2>Qué gusto verte</h2><p>Ingresa a tu espacio de trabajo.</p>
          <label>Correo electrónico<input v-model.trim="login.email" type="email" autocomplete="email" required placeholder="nombre@taller.com" /></label>
          <label>Contraseña<input v-model="login.password" type="password" autocomplete="current-password" required placeholder="Tu contraseña" /></label>
          <div class="login-support"><button type="button" class="recovery-link" @click="showRecoveryPlaceholder">¿Olvidaste tu contraseña?</button></div>
          <button class="primary" :disabled="busy">{{ busy ? 'Validando…' : 'Entrar al sistema' }}</button>
        </form>
        <form v-else-if="mode === 'login' && loginStage === 'enrollment'" @submit.prevent="submitPhoneEnrollment">
          <div class="otp-heading"><span class="otp-icon" aria-hidden="true">✦</span><div><p class="eyebrow">SEGURIDAD DE LA CUENTA · PASO 1 DE 2</p><h2>Vincula tu WhatsApp</h2></div></div><p>Confirma tus datos y registra el teléfono donde recibirás el código temporal al iniciar sesión.</p>
          <label>Correo electrónico<input v-model.trim="login.email" type="email" autocomplete="email" required /></label>
          <label>Contraseña<input v-model="login.password" type="password" autocomplete="current-password" required /></label>
          <label>Teléfono con lada de país<input class="phone-entry" v-model.trim="login.phone" type="tel" autocomplete="tel" inputmode="tel" required minlength="10" maxlength="25" placeholder="+52 55 1234 5678" /><small>En México puedes escribir 10 dígitos; para otros países incluye la lada.</small></label>
          <div class="otp-assurance"><span aria-hidden="true">✓</span><p>El teléfono se verificará con un código de un solo uso que vence en 5 minutos.</p></div>
          <button class="primary" :disabled="busy">{{ busy ? 'Enviando código…' : 'Verificar teléfono' }}</button>
          <button class="recovery-link otp-back" type="button" :disabled="busy" @click="backToCredentials">Volver al inicio de sesión</button>
        </form>
        <form v-else-if="mode === 'login' && loginStage === 'otp'" class="otp-verification-form" @submit.prevent="submitOtp">
          <div class="otp-heading"><span class="otp-icon otp-icon-whatsapp" aria-hidden="true">◉</span><div><p class="eyebrow">VERIFICACIÓN EN DOS PASOS · PASO 2 DE 2</p><h2>Confirma que eres tú</h2></div></div>
          <p>Enviamos un código de acceso a este WhatsApp:</p>
          <div class="otp-destination"><span class="otp-destination-icon" aria-hidden="true">✆</span><div><small>WHATSAPP VERIFICADO</small><strong>{{ challenge?.phone }}</strong></div></div>
          <label class="otp-code-label">Código de verificación
            <div class="otp-input-wrap" :class="{ 'is-complete': otpCode.length === 6 }">
              <TransitionGroup name="otp-digit" tag="div" class="otp-slots" aria-hidden="true">
                <span v-for="index in 6" :key="`${index}-${otpCode[index - 1] || 'empty'}`" class="otp-slot" :class="{ 'is-filled': !!otpCode[index - 1], 'is-current': otpCode.length === index - 1 && otpCode.length < 6 }">{{ otpCode[index - 1] }}</span>
              </TransitionGroup>
              <input class="otp-native-input" v-model.trim="otpCode" @input="sanitizeOtp" type="text" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" minlength="6" maxlength="6" required aria-label="Código de verificación de seis dígitos" aria-describedby="otp-code-help" />
            </div>
          </label>
          <div class="otp-progress-note" :class="{ 'is-complete': otpCode.length === 6 }"><span aria-hidden="true">{{ otpCode.length === 6 ? '✓' : '·' }}</span>{{ otpCode.length === 6 ? 'Se capturaron los 6 dígitos. Ya puedes confirmar.' : `${otpCode.length} de 6 dígitos` }}</div>
          <div id="otp-code-help" class="otp-expiry"><span aria-hidden="true">◷</span>Vence en {{ Math.ceil((challenge?.expiresIn ?? 300) / 60) }} minutos <span class="otp-separator">·</span> un solo uso</div>
          <button class="primary" :disabled="busy">{{ busy ? 'Verificando…' : 'Verificar y entrar' }}</button>
          <div class="otp-actions"><span>¿No recibiste el mensaje?</span><button type="button" class="recovery-link" :disabled="busy" @click="resendOtp">Reenviar código</button></div>
          <button class="recovery-link otp-back" type="button" :disabled="busy" @click="backToCredentials">Usar otra cuenta</button>
        </form>
        <form v-else @submit.prevent="submitRegistration">
          <div class="registration-mode" role="group" aria-label="Tipo de cuenta"><button type="button" :class="{ active: registerKind === 'workshop' }" @click="registerKind = 'workshop'">Cuenta de taller</button><button type="button" :class="{ active: registerKind === 'customer' }" @click="registerKind = 'customer'">Soy cliente</button></div>
          <div v-if="registerKind === 'workshop'">
            <h2>Abre tu operación</h2><p>Crea tu cuenta y el primer taller.</p>
            <div class="creation-progress" aria-label="Progreso de creación de cuenta y taller"><div :class="{ current: registerStep === 1, complete: registerStep > 1 }"><span>1</span><small>Cuenta y taller</small></div><i></i><div :class="{ current: registerStep === 2, complete: registerStep > 2 }"><span>2</span><small>Ubicación</small></div><i></i><div :class="{ current: registerStep === 3 }"><span>3</span><small>Confirmar</small></div></div>
            <div class="field-grid"><label>Tu nombre<input v-model.trim="register.fullName" required minlength="3" placeholder="Nombre completo" /></label><label>Nombre del taller<input v-model.trim="register.workshopName" required minlength="3" placeholder="Taller del Norte" /></label></div>
            <label>RFC del taller<input v-model.trim="register.workshopTaxId" required minlength="12" maxlength="13" pattern="[A-Za-zÑñ&]{3,4}[0-9]{6}[A-Za-z0-9]{3}" placeholder="ABC010203AB1" style="text-transform: uppercase" /><small>12 o 13 caracteres; se convertirá a mayúsculas.</small></label>
            <WorkshopAddressFields v-model="register.address" :locality-optional="true" @notice="(kind, text) => emit('notice', kind, text)" />
            <label>Teléfono de WhatsApp con lada<input v-model.trim="register.phone" type="tel" autocomplete="tel" inputmode="tel" required minlength="10" maxlength="25" placeholder="521234567890" /><small>Se usará como segundo factor. En México puedes escribir 10 dígitos.</small></label>
            <label>Correo electrónico<input v-model.trim="register.email" type="email" autocomplete="email" required placeholder="nombre@taller.com" /></label>
            <div class="field-grid"><label>Contraseña<input v-model="register.password" type="password" autocomplete="new-password" required minlength="12" placeholder="12 caracteres mínimo" /></label><label>Confirmar contraseña<input v-model="register.confirmation" type="password" autocomplete="new-password" required placeholder="Repite tu contraseña" /></label></div>
            <button class="primary" :disabled="busy">{{ busy ? 'Creando…' : 'Crear cuenta y taller' }}</button>
          </div>
          <div v-else>
            <h2>Activa tu acceso de cliente</h2><p>Usa los datos con los que el taller registró tu ficha.</p>
            <label>Nombre completo<input v-model.trim="customerRegister.fullName" required minlength="5" pattern="[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]+" placeholder="Nombre y apellidos" /></label>
            <label>Código de invitación<input v-model.trim="customerRegister.invitationCode" required minlength="32" maxlength="128" autocomplete="one-time-code" placeholder="Pide el código en tu taller" /><small>El código es personal, de un solo uso y vence en 48 horas.</small></label>
            <label>Correo electrónico<input v-model.trim="customerRegister.email" type="email" autocomplete="email" required placeholder="El correo registrado por el taller" /></label>
            <div class="field-grid"><label>Contraseña<input v-model="customerRegister.password" type="password" autocomplete="new-password" required minlength="12" placeholder="12 caracteres mínimo" /></label><label>Confirmar contraseña<input v-model="customerRegister.confirmation" type="password" autocomplete="new-password" required placeholder="Repite tu contraseña" /></label></div>
            <p class="auth-help">Solicita el código a recepción o administración. El nombre y correo deben coincidir con la ficha a la que se emitió.</p>
            <button class="primary" :disabled="busy">{{ busy ? 'Creando…' : 'Crear acceso de cliente' }}</button>
          </div>
        </form>
      </div>
    </section>
  </main>
</template>

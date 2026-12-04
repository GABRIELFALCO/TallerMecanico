<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { tallerMecanicoFacade } from '@/facades/TallerMecanicoFacade'
import type { Customer, MechanicOption, Vehicle, Workshop, WorkOrder, WorkOrderPart } from '@/types'

const emit = defineEmits<{ notice: [kind: 'success' | 'error', text: string] }>()

const workshops = ref<Workshop[]>([])
const selectedWorkshopId = ref('')
const orders = ref<WorkOrder[]>([])
const customers = ref<Customer[]>([])
const vehicles = ref<Vehicle[]>([])
const mechanics = ref<MechanicOption[]>([])
const selectedOrderId = ref('')
const loading = ref(false)
const saving = ref(false)
const editingReception = ref(false)
const selectedOrder = computed(() => orders.value.find((order) => order.id === selectedOrderId.value) ?? null)
const selectedWorkshop = computed(() => workshops.value.find((workshop) => workshop.id === selectedWorkshopId.value) ?? null)
const isStaff = computed(() => ['admin', 'reception'].includes(selectedWorkshop.value?.role ?? ''))
const canAdminister = computed(() => selectedWorkshop.value?.role === 'admin')
const filteredVehicles = computed(() => vehicles.value.filter((vehicle) => vehicle.customer_id === intake.customerId && vehicle.is_active))
const fuelNames: Record<string, string> = { empty: 'Vacío', quarter: '¼ de tanque', half: '½ tanque', three_quarters: '¾ de tanque', full: 'Lleno' }

function localDateTime(value = new Date()) {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
const intake = reactive({ customerId: '', vehicleId: '', mechanicId: '', intakeAt: localDateTime(), exitAt: localDateTime(new Date(Date.now() + 2 * 60 * 60 * 1000)), mileage: 0, fuel: 'half', symptoms: '', confirmed: false })
const evidenceFiles = ref<File[]>([])
const evidenceInput = ref<HTMLInputElement | null>(null)
const diagnosis = ref('')
const parts = ref<Array<{ name: string; quantity: number; unit_price: number }>>([])
const signedFile = ref<File | null>(null)
const mechanicForm = reactive({ fullName: '', email: '', password: '' })

function message(error: unknown, fallback: string) { return error instanceof Error ? error.message : fallback }
function resetForm() {
  intake.customerId = ''; intake.vehicleId = ''; intake.mechanicId = mechanics.value[0]?.id ?? ''
  intake.intakeAt = localDateTime(); intake.exitAt = localDateTime(new Date(Date.now() + 2 * 60 * 60 * 1000))
  intake.mileage = 0; intake.fuel = 'half'; intake.symptoms = ''; intake.confirmed = false; evidenceFiles.value = []
  if (evidenceInput.value) evidenceInput.value.value = ''
}
function fromDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(new Error(`No se pudo leer ${file.name}.`))
    reader.readAsDataURL(file)
  })
}
function chooseEvidence(event: Event) {
  const files = Array.from((event.target as HTMLInputElement).files ?? [])
  const allowed = files.filter((file) => ['image/jpeg', 'image/png', 'image/webp'].includes(file.type) && file.size <= 5 * 1024 * 1024)
  if (allowed.length !== files.length) emit('notice', 'error', 'Cada evidencia debe ser JPG, PNG o WebP y pesar hasta 5 MB.')
  if (evidenceFiles.value.length + allowed.length > 10) { emit('notice', 'error', 'La orden admite hasta 10 fotografías.'); return }
  evidenceFiles.value = [...evidenceFiles.value, ...allowed]
}
function statusName(status: WorkOrder['status']) { return status === 'active' ? 'Activa · recepción' : status === 'completed' ? 'Completada' : 'Cancelada' }
function attachmentUrl(order: WorkOrder, id: string) { return tallerMecanicoFacade.workOrderAttachmentUrl(order.workshop_id, order.id, id) }
function formatDate(value: string) { return new Date(value).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }) }
function openOrder(order: WorkOrder) {
  selectedOrderId.value = order.id
  diagnosis.value = order.diagnosis ?? ''
  parts.value = order.parts.map((part: WorkOrderPart) => ({ name: part.name, quantity: part.quantity, unit_price: part.unit_price }))
  editingReception.value = false
}
function closeOrder() {
  selectedOrderId.value = ''
  editingReception.value = false
  signedFile.value = null
}
function beginEdit(order: WorkOrder) {
  openOrder(order)
  intake.customerId = order.customer_id; intake.vehicleId = order.vehicle_id
  intake.mechanicId = order.assigned_mechanic_id; intake.intakeAt = order.intake_at.slice(0, 16)
  intake.exitAt = order.estimated_exit_at.slice(0, 16); intake.mileage = order.mileage
  intake.fuel = order.fuel_level; intake.symptoms = order.symptoms; editingReception.value = true
}
async function loadWorkshops() {
  try {
    workshops.value = await tallerMecanicoFacade.listWorkshops()
    const available = workshops.value.filter((item) => item.is_active && ['admin', 'reception', 'mechanic'].includes(item.role))
    selectedWorkshopId.value = available[0]?.id ?? ''
    if (!available.length) emit('notice', 'error', 'Tu cuenta no tiene un taller activo con acceso a órdenes de trabajo.')
  } catch (error) { emit('notice', 'error', message(error, 'No se pudieron cargar los talleres.')) }
}
async function loadOrders() {
  if (!selectedWorkshopId.value) { orders.value = []; return }
  loading.value = true
  try { orders.value = await tallerMecanicoFacade.listWorkOrders(selectedWorkshopId.value) }
  catch (error) { emit('notice', 'error', message(error, 'No se pudieron cargar las órdenes.')) }
  finally { loading.value = false }
}
async function loadCatalogs() {
  if (!selectedWorkshopId.value || !isStaff.value) { customers.value = []; vehicles.value = []; mechanics.value = []; return }
  try {
    const [customerItems, vehicleItems, mechanicItems] = await Promise.all([
      tallerMecanicoFacade.listCustomers(selectedWorkshopId.value),
      tallerMecanicoFacade.listWorkshopVehicles(selectedWorkshopId.value),
      tallerMecanicoFacade.listWorkOrderMechanics(selectedWorkshopId.value),
    ])
    customers.value = customerItems.filter((item) => item.is_active)
    vehicles.value = vehicleItems
    mechanics.value = mechanicItems
    if (!intake.mechanicId || !mechanics.value.some((item) => item.id === intake.mechanicId)) intake.mechanicId = mechanics.value[0]?.id ?? ''
  } catch (error) { emit('notice', 'error', message(error, 'No se pudieron cargar clientes, vehículos o mecánicos.')) }
}
async function loadWorkshopData() {
  selectedOrderId.value = ''
  await Promise.all([loadOrders(), loadCatalogs()])
}
watch(selectedWorkshopId, loadWorkshopData)
onMounted(loadWorkshops)

async function submitOrder() {
  if (saving.value) return
  saving.value = true
  try {
    if (!intake.mechanicId) throw new Error('Primero asigna o crea un usuario con rol de mecánico.')
    const photos = await Promise.all(evidenceFiles.value.map(fromDataUrl))
    const payload = {
      customer_id: intake.customerId, vehicle_id: intake.vehicleId, assigned_mechanic_id: intake.mechanicId,
      intake_at: intake.intakeAt, estimated_exit_at: intake.exitAt, mileage: intake.mileage,
      fuel_level: intake.fuel, symptoms: intake.symptoms, photo_data_urls: photos, confirm_order: intake.confirmed,
    }
    if (editingReception.value && selectedOrder.value) {
      await tallerMecanicoFacade.updateWorkOrder(selectedWorkshopId.value, selectedOrder.value.id, payload)
      for (const file of evidenceFiles.value) await tallerMecanicoFacade.addWorkOrderEvidence(selectedWorkshopId.value, selectedOrder.value.id, file.name, await fromDataUrl(file))
      evidenceFiles.value = []
      if (evidenceInput.value) evidenceInput.value.value = ''
      emit('notice', 'success', 'Datos de recepción y evidencias actualizados.')
      editingReception.value = false
    } else {
      const result = await tallerMecanicoFacade.createWorkOrder(selectedWorkshopId.value, payload)
      emit('notice', 'success', `Se creó la orden ${result.folio}.`)
      selectedOrderId.value = result.id
      resetForm()
    }
    await loadOrders()
  } catch (error) { emit('notice', 'error', message(error, 'No se pudo guardar la orden.')) }
  finally { saving.value = false }
}
function cancelEdit() { editingReception.value = false }
async function uploadMoreEvidence(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (!selectedOrder.value) return
  for (const file of files) {
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
      emit('notice', 'error', `${file.name}: usa JPG, PNG o WebP de hasta 5 MB.`); continue
    }
    try { await tallerMecanicoFacade.addWorkOrderEvidence(selectedWorkshopId.value, selectedOrder.value.id, file.name, await fromDataUrl(file)) }
    catch (error) { emit('notice', 'error', message(error, 'No se pudo agregar la evidencia.')) }
  }
  input.value = ''
  await loadOrders()
}
function addPart() { parts.value.push({ name: '', quantity: 1, unit_price: 0.01 }) }
function removePart(index: number) { parts.value.splice(index, 1) }
const subtotal = computed(() => parts.value.reduce((sum, item) => sum + (Number(item.quantity) || 0) * (Number(item.unit_price) || 0), 0))
async function submitDiagnosis() {
  if (!selectedOrder.value) return
  saving.value = true
  try {
    const result = await tallerMecanicoFacade.addWorkOrderDiagnosis(selectedWorkshopId.value, selectedOrder.value.id, diagnosis.value, parts.value.filter((part) => part.name.trim() && part.quantity > 0 && part.unit_price > 0))
    emit('notice', 'success', `Diagnóstico guardado. ${result.folio} quedó completada.`)
    await loadOrders()
  } catch (error) { emit('notice', 'error', message(error, 'No se pudo registrar el diagnóstico.')) }
  finally { saving.value = false }
}
async function cancelOrder(order: WorkOrder) {
  if (!window.confirm(`¿Cancelar la orden ${order.folio}? El vehículo podrá ingresar nuevamente después.`)) return
  try { await tallerMecanicoFacade.cancelWorkOrder(selectedWorkshopId.value, order.id); emit('notice', 'success', `${order.folio} fue cancelada.`); await loadOrders() }
  catch (error) { emit('notice', 'error', message(error, 'No se pudo cancelar la orden.')) }
}
async function uploadSignedCopy() {
  if (!selectedOrder.value || !signedFile.value) return
  if (!['application/pdf', 'image/jpeg', 'image/png', 'image/webp'].includes(signedFile.value.type) || signedFile.value.size > 5 * 1024 * 1024) {
    emit('notice', 'error', 'El escaneo debe ser PDF o imagen y pesar hasta 5 MB.'); return
  }
  try { await tallerMecanicoFacade.uploadSignedWorkOrder(selectedWorkshopId.value, selectedOrder.value.id, signedFile.value.name, await fromDataUrl(signedFile.value)); emit('notice', 'success', 'Se guardó el escaneo firmado en el historial.'); signedFile.value = null; await loadOrders() }
  catch (error) { emit('notice', 'error', message(error, 'No se pudo subir el escaneo firmado.')) }
}
function printOrder() { window.print() }
async function createMechanic() {
  try {
    const result = await tallerMecanicoFacade.createMechanicAccount(selectedWorkshopId.value, mechanicForm.fullName, mechanicForm.email, mechanicForm.password)
    emit('notice', 'success', result.message)
    mechanicForm.fullName = ''; mechanicForm.email = ''; mechanicForm.password = ''
    await loadCatalogs()
  } catch (error) { emit('notice', 'error', message(error, 'No se pudo crear la cuenta de mecánico.')) }
}
</script>

<template>
  <main class="dashboard work-orders-page">
    <section class="dashboard-title roles-heading"><p class="eyebrow">RECEPCIÓN Y SERVICIO</p><h1>Órdenes de trabajo.</h1><p>Registra el ingreso, conserva la evidencia y sigue el diagnóstico hasta completar la orden.</p></section>
    <section class="customer-toolbar form-card"><label>Taller<select v-model="selectedWorkshopId"><option value="" disabled>Selecciona un taller</option><option v-for="workshop in workshops.filter((item) => item.is_active && ['admin', 'reception', 'mechanic'].includes(item.role))" :key="workshop.id" :value="workshop.id">{{ workshop.name }} · {{ workshop.role === 'mechanic' ? 'Mecánico' : workshop.role === 'admin' ? 'Administrador' : 'Recepción' }}</option></select></label><span v-if="selectedWorkshop" class="selected-workshop">{{ selectedWorkshop.name }} · {{ selectedWorkshop.is_active ? 'Activo' : 'Inactivo' }}</span><span class="table-count">{{ orders.length }} {{ orders.length === 1 ? 'orden visible' : 'órdenes visibles' }}</span></section>

    <section v-if="canAdminister" class="form-card mechanic-create-card"><div><p class="eyebrow">PERSONAL DEL TALLER</p><h2>Crear cuenta de mecánico</h2><p>Al iniciar sesión, la persona definirá su patrón de acceso después de validar su contraseña.</p></div><form @submit.prevent="createMechanic"><label>Nombre completo<input v-model.trim="mechanicForm.fullName" required minlength="5" maxlength="120" autocomplete="name" /></label><label>Correo<input v-model.trim="mechanicForm.email" required type="email" autocomplete="email" /></label><label>Contraseña inicial<input v-model="mechanicForm.password" required type="password" minlength="12" maxlength="128" autocomplete="new-password" /><small>Mínimo 12 caracteres, con mayúscula, minúscula y número.</small></label><button class="primary">Crear usuario y asignar rol</button></form></section>

    <div class="work-orders-layout" :class="{ 'mechanic-work-orders-layout': !isStaff }">
      <section v-if="isStaff" class="form-card work-order-form-card">
        <div class="table-heading"><div><p class="eyebrow">{{ editingReception ? 'CORREGIR RECEPCIÓN' : 'NUEVO INGRESO' }}</p><h2>{{ editingReception ? `Editar ${selectedOrder?.folio}` : 'Dar de alta orden' }}</h2></div></div>
        <form class="work-order-form" @submit.prevent="submitOrder">
          <label>Cliente<select v-model="intake.customerId" required><option value="" disabled>Selecciona cliente</option><option v-for="customer in customers" :key="customer.id" :value="customer.id">{{ customer.full_name }}</option></select></label>
          <label>Vehículo<select v-model="intake.vehicleId" required :disabled="!intake.customerId"><option value="" disabled>Selecciona vehículo</option><option v-for="vehicle in filteredVehicles" :key="vehicle.id" :value="vehicle.id">{{ vehicle.brand }} {{ vehicle.model }} · {{ vehicle.plate }}</option></select></label>
          <label>Mecánico responsable<select v-model="intake.mechanicId" required><option value="" disabled>Selecciona mecánico</option><option v-for="mechanic in mechanics" :key="mechanic.id" :value="mechanic.id">{{ mechanic.full_name }} · {{ mechanic.email }}</option></select></label>
          <label>Fecha y hora de entrada<input v-model="intake.intakeAt" type="datetime-local" required /></label>
          <label>Salida estimada<input v-model="intake.exitAt" type="datetime-local" required /></label>
          <label>Kilometraje de entrada<input v-model.number="intake.mileage" type="number" min="0" max="2000000" required /></label>
          <label>Combustible<select v-model="intake.fuel"><option value="empty">Vacío</option><option value="quarter">¼ de tanque</option><option value="half">½ tanque</option><option value="three_quarters">¾ de tanque</option><option value="full">Lleno</option></select></label>
          <label class="full-row">Síntomas reportados<textarea v-model.trim="intake.symptoms" required minlength="5" maxlength="4000" rows="3" placeholder="Describe lo que reporta el cliente…"></textarea></label>
          <label class="full-row photo-upload-field">Fotos del vehículo <small>(al menos 1 al registrar; hasta 10, JPG/PNG/WebP, máx. 5 MB cada una)</small><input ref="evidenceInput" type="file" accept="image/jpeg,image/png,image/webp" multiple :required="!editingReception" @change="chooseEvidence" /><small>{{ evidenceFiles.length }} foto(s) seleccionada(s)</small></label>
          <ul v-if="evidenceFiles.length" class="selected-files"><li v-for="(file, index) in evidenceFiles" :key="`${file.name}-${index}`">{{ file.name }}</li></ul>
          <label v-if="!editingReception" class="confirmation-check full-row"><input v-model="intake.confirmed" type="checkbox" required /> Confirmo que los datos y el vehículo corresponden a esta recepción.</label>
          <div class="form-actions full-row"><button v-if="editingReception" type="button" class="secondary" @click="cancelEdit">Dejar de editar</button><button class="primary" :disabled="saving || !mechanics.length">{{ saving ? 'Guardando…' : editingReception ? 'Guardar cambios' : 'Confirmar orden' }}</button></div>
        </form>
        <p v-if="!mechanics.length" class="form-error">Aún no hay mecánicos asignados. El administrador debe crear o asignar una cuenta con rol mecánico.</p>
      </section>

      <section class="form-card work-order-list-card"><div class="table-heading"><div><p class="eyebrow">HISTORIAL</p><h2>Órdenes registradas</h2></div><span class="table-count">{{ orders.length }} {{ orders.length === 1 ? 'orden' : 'órdenes' }}</span></div>
        <div v-if="loading" class="empty-state table-empty">Cargando órdenes…</div>
        <div v-else-if="orders.length" class="role-table-wrap"><table class="role-table work-orders-table" aria-label="Órdenes de trabajo"><thead><tr><th>Folio</th><th>Cliente y vehículo</th><th>Ingreso</th><th>Estado</th><th>Acción</th></tr></thead><tbody><tr v-for="order in orders" :key="order.id" :class="{ 'selected-order-row': order.id === selectedOrderId }"><td data-label="Folio"><strong>{{ order.folio }}</strong></td><td data-label="Cliente y vehículo"><strong>{{ order.customer.name }}</strong><small>{{ order.vehicle.brand }} {{ order.vehicle.model }} · {{ order.vehicle.plate }}</small></td><td data-label="Ingreso">{{ formatDate(order.intake_at) }}</td><td data-label="Estado"><span class="status-pill" :class="order.status === 'active' ? 'active' : order.status === 'completed' ? 'completed' : 'disabled'"><span class="status-dot"></span>{{ statusName(order.status) }}</span></td><td data-label="Acción"><div class="work-order-row-actions"><button type="button" class="table-action" @click="openOrder(order)">Consultar</button><button v-if="isStaff && order.status === 'active'" type="button" class="table-action" @click="beginEdit(order)">Corregir</button><button v-if="canAdminister && order.status !== 'canceled'" type="button" class="table-action danger" @click="cancelOrder(order)">Cancelar</button></div></td></tr></tbody></table></div>
        <div v-else class="empty-state table-empty">No hay órdenes para este taller todavía.</div>
      </section>
    </div>

    <div v-if="selectedOrder" class="work-order-detail-backdrop" role="presentation" tabindex="-1" autofocus @click.self="closeOrder" @keydown.esc.stop="closeOrder">
      <section class="form-card work-order-detail" role="dialog" aria-modal="true" aria-labelledby="work-order-detail-title">
      <div class="table-heading"><div><p class="eyebrow">DETALLE DE LA ORDEN</p><h2 id="work-order-detail-title">{{ selectedOrder.folio }} <span class="status-pill" :class="selectedOrder.status === 'active' ? 'active' : selectedOrder.status === 'completed' ? 'completed' : 'disabled'">{{ statusName(selectedOrder.status) }}</span></h2></div><div class="work-order-detail-actions"><button class="secondary" type="button" @click="printOrder">Imprimir / Guardar PDF</button><button class="secondary work-order-close" type="button" aria-label="Cerrar detalle de la orden" @click="closeOrder">Cerrar</button></div></div>
      <div class="work-order-facts"><div><span>Cliente</span><strong>{{ selectedOrder.customer.name }}</strong><small>{{ selectedOrder.customer.phone }} · {{ selectedOrder.customer.email }}</small></div><div><span>Vehículo</span><strong>{{ selectedOrder.vehicle.brand }} {{ selectedOrder.vehicle.model }} {{ selectedOrder.vehicle.year }}</strong><small>VIN {{ selectedOrder.vehicle.vin }} · Serie {{ selectedOrder.vehicle.serial_number }} · Placa {{ selectedOrder.vehicle.plate }}</small></div><div><span>Entrada</span><strong>{{ formatDate(selectedOrder.intake_at) }}</strong><small>{{ selectedOrder.mileage.toLocaleString() }} km · {{ fuelNames[selectedOrder.fuel_level] }}</small></div><div><span>Salida estimada</span><strong>{{ formatDate(selectedOrder.estimated_exit_at) }}</strong></div><div><span>Mecánico responsable</span><strong>{{ selectedOrder.mechanic?.full_name || 'Cuenta no disponible' }}</strong><small>{{ selectedOrder.mechanic?.email || '' }}</small></div><div class="full-row"><span>Síntomas reportados</span><strong>{{ selectedOrder.symptoms }}</strong></div></div>
      <div v-if="selectedOrder.attachments.some((item) => item.kind === 'evidence')" class="work-order-evidence"><h3>Evidencia de recepción</h3><div class="evidence-grid"><img v-for="item in selectedOrder.attachments.filter((attachment) => attachment.kind === 'evidence')" :key="item.id" :src="attachmentUrl(selectedOrder, item.id)" :alt="item.file_name" /></div></div>
      <div v-if="isStaff && selectedOrder.status !== 'canceled'" class="attachment-control"><label>Agregar fotos de evidencia<input type="file" accept="image/jpeg,image/png,image/webp" multiple @change="uploadMoreEvidence" /></label></div>
      <section v-if="selectedOrder.status === 'active' && selectedWorkshop?.role === 'mechanic'" class="diagnosis-section"><p class="eyebrow">CAPTURA TÉCNICA</p><h3>Diagnóstico del mecánico</h3><label>Diagnóstico<textarea v-model.trim="diagnosis" required minlength="5" maxlength="6000" rows="4" placeholder="Describe las revisiones y el diagnóstico técnico…"></textarea></label><div class="parts-heading"><div><h4>Refacciones</h4><p>Captura el costo unitario. El sistema suma 16% de IVA.</p></div><button class="secondary" type="button" @click="addPart">Agregar refacción</button></div><div v-for="(part, index) in parts" :key="index" class="part-row"><label>Refacción<input v-model.trim="part.name" maxlength="120" placeholder="Nombre de refacción" /></label><label>Cantidad<input v-model.number="part.quantity" type="number" min="1" max="10000" /></label><label>Precio unitario<input v-model.number="part.unit_price" type="number" min="0.01" step="0.01" /></label><button class="table-action danger" type="button" @click="removePart(index)">Quitar</button></div><div class="parts-total"><span>Subtotal {{ subtotal.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</span><span>IVA 16% {{ (subtotal * .16).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</span><strong>Total {{ (subtotal * 1.16).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</strong></div><button class="primary" :disabled="saving || diagnosis.length < 5" @click="submitDiagnosis">{{ saving ? 'Guardando…' : 'Guardar diagnóstico y completar' }}</button></section>
      <section v-else-if="selectedOrder.diagnosis" class="diagnosis-section"><h3>Diagnóstico</h3><p>{{ selectedOrder.diagnosis }}</p><div v-if="selectedOrder.parts.length" class="role-table-wrap"><table class="role-table"><thead><tr><th>Refacción</th><th>Cantidad</th><th>Precio unitario</th><th>Importe</th></tr></thead><tbody><tr v-for="part in selectedOrder.parts" :key="part.id"><td>{{ part.name }}</td><td>{{ part.quantity }}</td><td>{{ part.unit_price.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</td><td>{{ part.line_total.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</td></tr></tbody></table></div><div class="parts-total"><span>Subtotal {{ selectedOrder.subtotal.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</span><span>IVA 16% {{ selectedOrder.tax.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</span><strong>Total {{ selectedOrder.total.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</strong></div></section>
      <section v-if="selectedOrder.status === 'completed' && isStaff" class="signed-copy-section"><h3>Documento firmado</h3><p>Imprime la orden, reúne las firmas del cliente y del responsable, escanéala y adjunta aquí el PDF o imagen.</p><div v-for="item in selectedOrder.attachments.filter((attachment) => attachment.kind === 'signed')" :key="item.id" class="signed-file"><a :href="attachmentUrl(selectedOrder, item.id)" target="_blank" rel="noopener">{{ item.file_name }}</a><small>{{ formatDate(item.created_at) }}</small></div><label>Escaneo firmado<input type="file" accept="application/pdf,image/jpeg,image/png,image/webp" @change="signedFile = ($event.target as HTMLInputElement).files?.[0] ?? null" /></label><button class="primary" :disabled="!signedFile" @click="uploadSignedCopy">Guardar escaneo</button></section>
      </section>
    </div>

    <section v-if="selectedOrder" class="work-order-print" aria-hidden="true">
      <div class="work-order-watermark">{{ selectedWorkshop?.name || 'TALLER MECÁNICO' }}</div>
      <div class="print-content">
        <header class="print-header"><div class="print-brand"><span class="print-monogram">TM</span><div><p class="print-kicker">SERVICIO AUTOMOTRIZ</p><h1>{{ selectedWorkshop?.name || 'Taller Mecánico' }}</h1><small>Recepción · Diagnóstico · Servicio</small></div></div><div class="print-order-ref"><span>ORDEN DE TRABAJO</span><strong>{{ selectedOrder.folio }}</strong><small>{{ statusName(selectedOrder.status) }}</small></div></header>
        <div class="print-rule"></div>
        <div class="print-date-row"><span>Fecha y hora de recepción</span><strong>{{ formatDate(selectedOrder.intake_at) }}</strong><span>Salida estimada</span><strong>{{ formatDate(selectedOrder.estimated_exit_at) }}</strong></div>
        <div class="print-section-heading"><span>01</span><h2>Datos del cliente</h2></div>
        <div class="print-info-grid"><div><small>CLIENTE</small><strong>{{ selectedOrder.customer.name }}</strong></div><div><small>TELÉFONO</small><strong>{{ selectedOrder.customer.phone }}</strong></div><div class="print-span-2"><small>CORREO ELECTRÓNICO</small><strong>{{ selectedOrder.customer.email }}</strong></div></div>
        <div class="print-section-heading"><span>02</span><h2>Vehículo recibido</h2></div>
        <div class="print-info-grid"><div><small>MARCA Y MODELO</small><strong>{{ selectedOrder.vehicle.brand }} {{ selectedOrder.vehicle.model }} · {{ selectedOrder.vehicle.year }}</strong></div><div><small>VERSIÓN / COLOR</small><strong>{{ selectedOrder.vehicle.version || '—' }} · {{ selectedOrder.vehicle.color || '—' }}</strong></div><div><small>PLACAS</small><strong>{{ selectedOrder.vehicle.plate }}</strong></div><div><small>KILOMETRAJE</small><strong>{{ selectedOrder.mileage.toLocaleString() }} km</strong></div><div class="print-span-2"><small>VIN</small><strong>{{ selectedOrder.vehicle.vin }}</strong></div><div class="print-span-2"><small>NÚMERO DE SERIE</small><strong>{{ selectedOrder.vehicle.serial_number }}</strong></div><div><small>NIVEL DE COMBUSTIBLE</small><strong>{{ fuelNames[selectedOrder.fuel_level] }}</strong></div><div><small>MECÁNICO RESPONSABLE</small><strong>{{ selectedOrder.mechanic?.full_name || 'Sin asignar' }}</strong></div></div>
        <div class="print-section-heading"><span>03</span><h2>Reporte y diagnóstico</h2></div>
        <div class="print-note"><small>SÍNTOMAS REPORTADOS POR EL CLIENTE</small><p>{{ selectedOrder.symptoms }}</p></div>
        <div class="print-note print-diagnosis"><small>DIAGNÓSTICO DEL MECÁNICO</small><p>{{ selectedOrder.diagnosis || 'Pendiente de captura por el mecánico.' }}</p></div>
        <div class="print-section-heading"><span>04</span><h2>Refacciones y costos</h2></div>
        <table class="print-parts-table"><thead><tr><th>Descripción</th><th>Cant.</th><th>Precio unitario</th><th>Importe</th></tr></thead><tbody><tr v-for="part in selectedOrder.parts" :key="part.id"><td>{{ part.name }}</td><td>{{ part.quantity }}</td><td>{{ part.unit_price.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</td><td>{{ part.line_total.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</td></tr><tr v-if="!selectedOrder.parts.length"><td colspan="4" class="print-empty-parts">Sin refacciones registradas.</td></tr></tbody></table>
        <div class="print-totals"><div><span>Subtotal</span><strong>{{ selectedOrder.subtotal.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</strong></div><div><span>IVA (16%)</span><strong>{{ selectedOrder.tax.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</strong></div><div class="print-grand-total"><span>Total</span><strong>{{ selectedOrder.total.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) }}</strong></div></div>
        <p class="print-acceptance">Confirmo que recibí la información de esta orden y acepto el diagnóstico y los conceptos indicados. La firma acredita la recepción de esta orden de servicio.</p>
        <div class="signature-grid"><div><i></i><strong>{{ selectedOrder.customer.name }}</strong><small>Nombre y firma de aceptación del cliente</small></div><div><i></i><strong>{{ selectedWorkshop?.name || 'Responsable del taller' }}</strong><small>Nombre y firma del dueño o administrador</small></div></div>
        <footer class="print-footer"><span>{{ selectedWorkshop?.name || 'Taller Mecánico' }}</span><span>{{ selectedOrder.folio }} · Documento para firma</span></footer>
      </div>
    </section>
  </main>
</template>

<style scoped>
.work-orders-page { max-width: 1500px; }
.work-orders-layout { display: grid; grid-template-columns: minmax(370px, .9fr) minmax(480px, 1.1fr); align-items: start; gap: 1.2rem; }
.work-orders-layout.mechanic-work-orders-layout { grid-template-columns: minmax(0, 1fr); }
.work-order-form-card, .work-order-list-card, .work-order-detail, .mechanic-create-card { min-width: 0; margin-top: 1rem; }
.work-orders-page .work-order-list-card { width: 100%; box-sizing: border-box; }
.work-orders-page .role-table-wrap { width: 100%; }
.mechanic-create-card > div { max-width: 740px; }
.mechanic-create-card form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .85rem; max-width: 1000px; align-items: end; }
.work-order-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .85rem; margin-top: 1rem; }
.work-order-form label, .mechanic-create-card label, .diagnosis-section label, .signed-copy-section label, .attachment-control label { display: grid; gap: .4rem; color: #324e4b; font-size: .84rem; font-weight: 600; }
.work-order-form input, .work-order-form select, .work-order-form textarea, .mechanic-create-card input, .diagnosis-section textarea, .part-row input, .signed-copy-section input, .attachment-control input { box-sizing: border-box; width: 100%; border: 1px solid #cfdad3; border-radius: 7px; background: #fff; padding: .7rem; color: #183c47; font: inherit; }
.work-order-form textarea, .diagnosis-section textarea { resize: vertical; }
.work-order-form small, .mechanic-create-card small { color: #788a83; font-size: .72rem; font-weight: 400; }
.full-row { grid-column: 1 / -1; }
.form-actions { display: flex; justify-content: end; gap: .6rem; }
.confirmation-check { display: flex !important; align-items: center; gap: .5rem !important; }
.confirmation-check input { width: auto; }
.selected-files { grid-column: 1 / -1; margin: -.4rem 0 0; padding-left: 1.2rem; color: #687c74; font-size: .78rem; }
.work-orders-table { width: 100%; min-width: 0; table-layout: fixed; }
.work-orders-table th:nth-child(1), .work-orders-table td:nth-child(1) { width: 15%; }
.work-orders-table th:nth-child(2), .work-orders-table td:nth-child(2) { width: 27%; }
.work-orders-table th:nth-child(3), .work-orders-table td:nth-child(3) { width: 22%; }
.work-orders-table th:nth-child(4), .work-orders-table td:nth-child(4) { width: 19%; }
.work-orders-table th:nth-child(5), .work-orders-table td:nth-child(5) { width: 17%; }
.work-orders-table td:first-child { display: table-cell; }
.work-orders-table td:nth-child(2) { display: table-cell; }
.work-orders-table td:nth-child(2) small { display: block; margin-top: .25rem; color: #80908a; }
.work-orders-table tr.selected-order-row td { background: #eef5ef; }
.status-pill.completed { color: #255d77; background: #e5f1f5; }
.work-order-row-actions, .work-order-detail-actions { display: flex; align-items: center; flex-wrap: wrap; gap: .4rem; }
.work-order-detail-backdrop { position: fixed; z-index: 35; inset: 0; display: grid; place-items: center; padding: clamp(.75rem, 3vw, 2rem); background: rgb(8 20 27 / 66%); backdrop-filter: blur(5px); animation: work-order-overlay-in .18s ease-out; }
.work-order-detail { width: min(1120px, 100%); max-height: 92vh; overflow: auto; overscroll-behavior: contain; box-sizing: border-box; margin: 0; padding: clamp(1rem, 2.5vw, 2rem); box-shadow: 0 24px 80px rgb(0 0 0 / 30%); animation: work-order-card-in .22s ease-out; }
.work-order-detail .table-heading { align-items: flex-start; gap: 1rem; }
.work-order-close { flex: 0 0 auto; }
@keyframes work-order-overlay-in { from { opacity: 0; } to { opacity: 1; } }
@keyframes work-order-card-in { from { opacity: 0; transform: translateY(14px) scale(.985); } to { opacity: 1; transform: translateY(0) scale(1); } }
.work-order-detail .table-heading h2 { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; }
.work-order-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .9rem; margin-top: 1.2rem; }
.work-order-facts > div { display: grid; gap: .25rem; min-width: 0; padding: .75rem; border: 1px solid #e4eae5; border-radius: 8px; }
.work-order-facts span { color: #788a83; font-size: .7rem; text-transform: uppercase; letter-spacing: .05em; }
.work-order-facts strong { color: #173148; overflow-wrap: anywhere; }
.work-order-facts small { color: #788a83; overflow-wrap: anywhere; }
.work-order-evidence, .diagnosis-section, .signed-copy-section, .attachment-control { margin-top: 1.2rem; padding-top: 1rem; border-top: 1px solid #e5ebe7; }
.work-order-evidence h3, .diagnosis-section h3, .signed-copy-section h3 { margin: 0 0 .7rem; color: #173148; }
.evidence-grid { display: flex; gap: .7rem; flex-wrap: wrap; }
.evidence-grid img { width: 140px; height: 110px; border-radius: 8px; border: 1px solid #dce4df; object-fit: cover; }
.attachment-control label { max-width: 420px; }
.diagnosis-section > p, .signed-copy-section > p { color: #687c74; line-height: 1.5; }
.parts-heading { display: flex; align-items: center; justify-content: space-between; gap: .7rem; margin: 1rem 0 .7rem; }
.parts-heading h4 { margin: 0; color: #173148; }
.parts-heading p { margin: .2rem 0 0; color: #788a83; font-size: .78rem; }
.part-row { display: grid; grid-template-columns: minmax(160px, 1fr) 100px 140px auto; align-items: end; gap: .55rem; margin-bottom: .6rem; }
.parts-total { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 1rem; margin: 1rem 0; color: #526962; font-size: .85rem; }
.parts-total strong { color: #173148; }
.signed-file { display: flex; gap: 1rem; align-items: center; margin: .5rem 0; }
.signed-file small { color: #788a83; }
.signed-copy-section label { max-width: 420px; margin: 1rem 0; }
.work-order-print { display: none; }
@media (max-width: 1100px) { .work-orders-layout { grid-template-columns: 1fr; } }
@media (max-width: 760px) {
  .work-orders-page .role-table-wrap { overflow: visible; }
  .work-orders-table, .work-orders-table tbody, .work-orders-table tr, .work-orders-table td { display: block; width: 100%; }
  .work-orders-table { table-layout: auto; }
  .work-orders-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; clip-path: inset(50%); }
  .work-orders-table tr { box-sizing: border-box; margin: 0 0 .8rem; padding: .65rem .8rem; border: 1px solid #dce5df; border-radius: 10px; }
  .work-orders-table td, .work-orders-table td:nth-child(2) { box-sizing: border-box; display: grid; grid-template-columns: minmax(6.5rem, 35%) minmax(0, 1fr); align-items: start; gap: .75rem; width: 100%; padding: .45rem 0; border: 0; overflow-wrap: anywhere; }
  .work-orders-table td::before { content: attr(data-label); color: #71827b; font-size: .7rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; }
  .work-orders-table td[data-label="Cliente y vehículo"] small { grid-column: 2; margin-top: -.4rem; }
  .work-order-row-actions { grid-column: 2; }
  .work-orders-table tr.selected-order-row td { background: transparent; }
  .work-order-detail-backdrop { align-items: end; padding: .5rem; }
  .work-order-detail { width: 100%; max-height: 95vh; border-radius: 16px 16px 8px 8px; }
  .work-order-detail .table-heading { flex-direction: column; }
  .work-order-detail-actions { width: 100%; }
  .work-order-detail-actions > button { flex: 1; }
}
@media (max-width: 650px) { .work-order-form, .mechanic-create-card form, .work-order-facts { grid-template-columns: 1fr; }.full-row { grid-column: auto; }.part-row { grid-template-columns: 1fr 1fr; }.part-row label:first-child { grid-column: 1 / -1; }.parts-total { justify-content: start; } }
@media (prefers-reduced-motion: reduce) { .work-order-detail-backdrop, .work-order-detail { animation: none; } }
@media print {
  :global(body) { background: #fff !important; }
  :global(body *) { visibility: hidden !important; }
  .work-order-print, .work-order-print * { visibility: visible !important; }
  @page { size: letter portrait; margin: 0; }
  .work-order-print { display: block !important; position: absolute; inset: 0; box-sizing: border-box; width: 216mm; height: 279mm; min-height: 0; padding: 10mm 13mm 8mm; overflow: hidden; color: #173148; background: #fff; font: 8.5pt/1.42 Arial, sans-serif; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  .work-order-watermark { position: absolute; z-index: 0; top: 43%; left: 50%; width: 180mm; overflow: hidden; transform: translate(-50%, -50%) rotate(-28deg); color: #163a50; opacity: .055; font: 700 29pt/1.2 Arial, sans-serif; letter-spacing: .08em; text-align: center; white-space: nowrap; }
  .print-content { position: relative; z-index: 1; }
  .print-header { display: flex; justify-content: space-between; align-items: center; gap: 8mm; }
  .print-brand { display: flex; align-items: center; gap: 4mm; min-width: 0; }
  .print-monogram { display: grid; place-items: center; flex: 0 0 15mm; width: 15mm; height: 15mm; border-radius: 50%; background: #143a4f; color: #e2b365; font-size: 12pt; font-weight: 700; letter-spacing: -.05em; }
  .print-kicker { margin: 0 0 1mm; color: #a57734; font-size: 6.5pt; font-weight: 700; letter-spacing: .16em; }
  .print-brand h1 { margin: 0; color: #102d42; font: 700 16pt/1.1 Arial, sans-serif; }
  .print-brand small { display: block; margin-top: 1mm; color: #63756f; font-size: 7pt; }
  .print-order-ref { display: grid; gap: 1mm; min-width: 43mm; padding: 3mm 4mm; border: 1px solid #dce4df; border-top: 2mm solid #d5a251; border-radius: 2mm; text-align: right; }
  .print-order-ref span { color: #687a75; font-size: 6pt; font-weight: 700; letter-spacing: .1em; }
  .print-order-ref strong { color: #123148; font-size: 16pt; }
  .print-order-ref small { color: #647670; font-size: 7pt; }
  .print-rule { height: .5mm; margin: 3mm 0 2mm; background: #173b50; }
  .print-date-row { display: grid; grid-template-columns: auto 1fr auto 1fr; align-items: center; gap: 1mm 3mm; padding: 1.5mm 3mm; border: 1px solid #dce4df; border-radius: 1.5mm; background: #f7f9f7; }
  .print-date-row span, .print-info-grid small, .print-note small { color: #6c7d77; font-size: 6pt; font-weight: 700; letter-spacing: .07em; }
  .print-section-heading { display: flex; align-items: center; gap: 2mm; margin: 2.5mm 0 1.5mm; padding-bottom: 1mm; border-bottom: 1px solid #dce4df; break-after: avoid; page-break-after: avoid; }
  .print-section-heading > span { display: grid; place-items: center; width: 6mm; height: 6mm; border-radius: 50%; background: #eaf0eb; color: #9b6e2d; font-size: 6pt; font-weight: 700; }
  .print-section-heading h2 { margin: 0; color: #14364b; font-size: 10pt; }
  .print-info-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1.5mm; }
  .print-info-grid > div { display: grid; align-content: start; gap: .5mm; min-height: 9mm; padding: 1.5mm 2mm; border: 1px solid #e2e8e3; border-radius: 1.5mm; background: #ffffffd9; }
  .print-info-grid strong { overflow-wrap: anywhere; color: #18374b; font-size: 8pt; }
  .print-span-2 { grid-column: span 2; }
  .print-note { min-height: 12mm; padding: 2mm 3mm; border: 1px solid #e0e7e2; border-left: 1mm solid #d2a04f; border-radius: 1.5mm; background: #ffffffdd; }
  .print-note p { margin: 1mm 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
  .print-diagnosis { min-height: 14mm; margin-top: 1.5mm; border-left-color: #315f72; }
  .print-parts-table { width: 100%; border-collapse: collapse; background: #ffffffdf; }
  .print-parts-table th, .print-parts-table td { padding: 1.7mm 2mm; border: 1px solid #dce4df; text-align: left; }
  .print-parts-table th { background: #eef3ef; color: #405b59; font-size: 6.5pt; text-transform: uppercase; letter-spacing: .04em; }
  .print-parts-table td:nth-child(n+2), .print-parts-table th:nth-child(n+2) { text-align: right; }
  .print-empty-parts { color: #74827d; text-align: center !important; }
  .print-totals { display: grid; justify-content: end; min-width: 68mm; gap: 1mm; margin: 1.5mm 0 0 auto; }
  .print-totals > div { display: flex; justify-content: space-between; gap: 8mm; }
  .print-grand-total { margin-top: 1mm; padding: 2mm 3mm; border-radius: 1mm; background: #143a4f; color: white; font-size: 10pt; }
  .print-acceptance { margin: 2.5mm 0 0; color: #536963; font-size: 7pt; }
  .signature-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12mm; margin-top: 7mm; text-align: center; break-inside: avoid; page-break-inside: avoid; }
  .signature-grid i { display: block; height: 12mm; border-bottom: 1px solid #50645f; }
  .signature-grid strong { display: block; min-height: 4mm; margin-top: 1.5mm; color: #18374b; font-size: 7pt; }
  .signature-grid small { display: block; margin-top: 1mm; color: #6a7974; font-size: 6pt; }
  .print-footer { display: flex; justify-content: space-between; margin-top: 3mm; padding-top: 1.5mm; border-top: 1px solid #dce4df; color: #778780; font-size: 6pt; break-inside: avoid; page-break-inside: avoid; }
}
</style>

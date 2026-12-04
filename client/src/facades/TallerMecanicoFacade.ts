import { api as backendApi, ApiError } from '@/api'
import type { Customer, CustomerRegistrationResult, LoginStart, MechanicOption, PostalCodeLookup, RoleAssignment, User, Vehicle, VehicleDetails, VehicleUpdateDetails, Workshop, WorkshopAddress, WorkOrder } from '@/types'

export interface CustomerRegistration {
  fullName: string
  phone: string
  email: string
}

/**
 * Facade del cliente web.
 *
 * Los componentes no conocen fetch, cookies, CSRF ni las rutas HTTP. Todas
 * las entradas al subsistema remoto pasan por esta fachada única.
 */
export class TallerMecanicoFacade {
  isUnauthenticated(error: unknown): boolean {
    return error instanceof ApiError && error.status === 401
  }

  getCurrentUser(): Promise<User> {
    return backendApi.me()
  }

  signIn(email: string, password: string): Promise<LoginStart> {
    return backendApi.login(email, password)
  }

  enrollPattern(challengeId: string, pattern: string, confirmation: string): Promise<User> {
    return backendApi.enrollPattern(challengeId, pattern, confirmation)
  }

  verifyPattern(challengeId: string, pattern: string): Promise<User> {
    return backendApi.verifyPattern(challengeId, pattern)
  }

  createAccount(fullName: string, email: string, password: string, phone: string, workshopName: string, workshopTaxId: string, address: WorkshopAddress): Promise<LoginStart> {
    return backendApi.register(fullName, email, password, phone, workshopName, workshopTaxId, address.state, address.municipality, address.locality, address.colony, address.postal_code)
  }

  activateCustomerAccount(email: string, password: string, activationCode: string): Promise<LoginStart> {
    return backendApi.activateCustomerAccount(email, password, activationCode)
  }

  signOut(): Promise<{ message: string }> {
    return backendApi.logout()
  }

  listWorkshops(): Promise<Workshop[]> {
    return backendApi.workshops()
  }

  createWorkshop(name: string, taxId: string, address: WorkshopAddress, photoDataUrl?: string): Promise<Workshop> {
    return backendApi.createWorkshop(name, taxId, address, photoDataUrl)
  }

  listAdminWorkshops(): Promise<Workshop[]> {
    return backendApi.adminWorkshops()
  }

  updateWorkshop(workshopId: string, name: string, taxId: string, address: WorkshopAddress, photoDataUrl?: string): Promise<Workshop> {
    return backendApi.updateWorkshop(workshopId, name, taxId, address, photoDataUrl)
  }

  updateWorkshopStatus(workshopId: string, isActive: boolean): Promise<{ message: string }> {
    return backendApi.updateWorkshopStatus(workshopId, isActive)
  }

  assignRole(workshopId: string, email: string, role: string): Promise<{ message: string }> {
    return backendApi.assignRole(workshopId, email, role)
  }

  listRoleAssignments(workshopId: string): Promise<RoleAssignment[]> {
    return backendApi.roleAssignments(workshopId)
  }

  updateRole(workshopId: string, membershipId: string, role: string): Promise<{ message: string }> {
    return backendApi.updateRole(workshopId, membershipId, role)
  }

  updateMemberStatus(workshopId: string, membershipId: string, isActive: boolean): Promise<{ message: string }> {
    return backendApi.updateMemberStatus(workshopId, membershipId, isActive)
  }

  resetMemberPattern(workshopId: string, email: string): Promise<{ message: string }> {
    return backendApi.resetMemberPattern(workshopId, email)
  }

  createMechanicAccount(workshopId: string, fullName: string, email: string, password: string): Promise<{ user_id: string; message: string }> {
    return backendApi.createMechanicAccount(workshopId, fullName, email, password)
  }

  registerCustomer(workshopId: string, registration: CustomerRegistration): Promise<CustomerRegistrationResult> {
    return backendApi.createCustomer(workshopId, registration.fullName, registration.phone, registration.email)
  }

  listCustomers(workshopId: string): Promise<Customer[]> {
    return backendApi.customers(workshopId)
  }

  createCustomerRegistrationInvitation(workshopId: string, customerId: string): Promise<{ invitation_code: string; expires_at: string; message: string }> {
    return backendApi.createCustomerRegistrationInvitation(workshopId, customerId)
  }

  updateCustomer(workshopId: string, customerId: string, fullName: string, phone: string, email: string): Promise<Customer> {
    return backendApi.updateCustomer(workshopId, customerId, fullName, phone, email)
  }

  updateCustomerStatus(workshopId: string, customerId: string, isActive: boolean): Promise<{ message: string; is_active: boolean }> {
    return backendApi.updateCustomerStatus(workshopId, customerId, isActive)
  }

  listVehicles(workshopId: string, customerId: string): Promise<Vehicle[]> {
    return backendApi.vehicles(workshopId, customerId)
  }

  registerVehicle(workshopId: string, customerId: string, vehicle: VehicleDetails, photoDataUrl?: string): Promise<Vehicle> {
    return backendApi.createVehicle(workshopId, customerId, vehicle, photoDataUrl)
  }

  listWorkshopVehicles(workshopId: string): Promise<Vehicle[]> {
    return backendApi.workshopVehicles(workshopId)
  }

  updateVehicle(workshopId: string, vehicleId: string, vehicle: VehicleUpdateDetails): Promise<Vehicle> {
    return backendApi.updateVehicle(workshopId, vehicleId, vehicle)
  }

  updateVehicleStatus(workshopId: string, vehicleId: string, isActive: boolean): Promise<{ message: string; is_active: boolean }> {
    return backendApi.updateVehicleStatus(workshopId, vehicleId, isActive)
  }

  listMyVehicles(workshopId: string): Promise<Vehicle[]> {
    return backendApi.myVehicles(workshopId)
  }

  listWorkOrderMechanics(workshopId: string): Promise<MechanicOption[]> { return backendApi.workOrderMechanics(workshopId) }
  listWorkOrders(workshopId: string): Promise<WorkOrder[]> { return backendApi.workOrders(workshopId) }
  createWorkOrder(workshopId: string, payload: Record<string, unknown>): Promise<WorkOrder> { return backendApi.createWorkOrder(workshopId, payload) }
  updateWorkOrder(workshopId: string, orderId: string, payload: Record<string, unknown>): Promise<WorkOrder> { return backendApi.updateWorkOrder(workshopId, orderId, payload) }
  addWorkOrderEvidence(workshopId: string, orderId: string, fileName: string, dataUrl: string): Promise<{ message: string }> { return backendApi.addWorkOrderEvidence(workshopId, orderId, fileName, dataUrl) }
  addWorkOrderDiagnosis(workshopId: string, orderId: string, diagnosis: string, parts: Array<{ name: string; quantity: number; unit_price: number }>): Promise<WorkOrder> { return backendApi.addWorkOrderDiagnosis(workshopId, orderId, diagnosis, parts) }
  uploadSignedWorkOrder(workshopId: string, orderId: string, fileName: string, dataUrl: string): Promise<{ message: string }> { return backendApi.uploadSignedWorkOrder(workshopId, orderId, fileName, dataUrl) }
  cancelWorkOrder(workshopId: string, orderId: string): Promise<{ message: string }> { return backendApi.cancelWorkOrder(workshopId, orderId) }
  workOrderAttachmentUrl(workshopId: string, orderId: string, attachmentId: string): string { return backendApi.workOrderAttachmentUrl(workshopId, orderId, attachmentId) }

  lookupPostalCode(postalCode: string): Promise<PostalCodeLookup> {
    return backendApi.lookupPostalCode(postalCode)
  }
}

export const tallerMecanicoFacade = new TallerMecanicoFacade()

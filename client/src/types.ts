export type Role = 'admin' | 'reception' | 'service_advisor' | 'technician' | 'mechanic' | 'customer' | 'system'

export interface Membership {
  workshop_id: string
  workshop_name: string
  workshop_active: boolean
  role: Role
}

export interface User {
  id: string
  full_name: string
  email: string
  is_verified: boolean
  memberships: Membership[]
}

export interface LoginStart {
  challenge_id?: string | null
  expires_in?: number | null
  requires_pattern_enrollment?: boolean
  requires_pattern?: boolean
}

export interface Workshop {
  id: string
  name: string
  tax_id: string | null
  state: string | null
  municipality: string | null
  locality: string | null
  colony: string | null
  postal_code: string | null
  photo_url?: string | null
  is_active: boolean
  role: Role
}

export type WorkshopSnapshot = Omit<Workshop, 'role'> & { role?: Role }

export interface Customer {
  id: string
  full_name: string
  phone: string
  email: string
  is_active: boolean
  workshop: WorkshopSnapshot
  message?: string
}

export interface CustomerRegistrationResult {
  id: string
  full_name: string
  phone: string
  email: string
  contacts: number
  account_created: boolean
  activation_code: string | null
  expires_at: string | null
  message: string
}

export interface Vehicle {
  id: string
  system_vin: string
  workshop_id: string
  customer_id: string
  vin: string
  plate: string
  brand: string
  model: string
  year: number
  version: string
  color: string
  mileage: number | null
  technician_id: string | null
  is_active: boolean
  photo_url?: string | null
  customer_name?: string | null
  customer_email?: string | null
  customer_phone?: string | null
  customer_is_active?: boolean
  message?: string
}

export type VehicleDetails = Pick<Vehicle, 'vin' | 'plate' | 'brand' | 'model' | 'year' | 'version' | 'color' | 'mileage'>
export type VehicleUpdateDetails = Omit<VehicleDetails, 'vin' | 'mileage'> & { mileage: number }

export interface WorkshopAddress {
  state: string
  municipality: string
  locality: string
  colony: string
  postal_code: string
}

export interface PostalSettlement {
  nombre: string
  tipo: string
  ciudad: string
  zona?: string
}

export interface PostalCodeLookup {
  cp: string
  estado: string
  municipio: string
  asentamientos: PostalSettlement[]
}

export interface RoleAssignment {
  membership_id: string
  user_id: string
  full_name: string
  email: string
  role: Role
  role_name: string
  is_active: boolean
  user_active: boolean
}

export interface MechanicOption { id: string; full_name: string; email: string }
export interface WorkOrderPart { id: string; name: string; quantity: number; unit_price: number; line_total: number }
export interface WorkOrderAttachment { id: string; kind: 'evidence' | 'signed'; file_name: string; content_type: string; created_at: string }
export interface WorkOrder {
  id: string
  folio: string
  folio_number: number
  workshop_id: string
  customer_id: string
  vehicle_id: string
  customer: { name: string; phone: string; email: string }
  vehicle: { brand: string; model: string; year: number; version: string; color: string; vin: string; serial_number: string; plate: string }
  assigned_mechanic_id: string
  mechanic: { full_name: string; email: string } | null
  intake_at: string
  estimated_exit_at: string
  mileage: number
  fuel_level: string
  symptoms: string
  diagnosis: string | null
  status: 'active' | 'completed' | 'canceled'
  parts: WorkOrderPart[]
  subtotal: number
  tax_rate: number
  tax: number
  total: number
  attachments: WorkOrderAttachment[]
  created_at: string
  canceled_at: string | null
}

export interface Notice {
  kind: 'success' | 'error'
  text: string
  durationMs?: number
}

export interface ConfirmationRequest {
  title: string
  message: string
  confirmLabel: string
  variant: 'standard' | 'danger'
}

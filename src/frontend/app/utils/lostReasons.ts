// Mirrors the backend's deals.services.OTHER_LOST_REASONS: this reason asks for a typed detail.
export function isOtherLostReason(name?: string): boolean {
  return ['outro', 'outros'].includes(name?.trim().toLowerCase() ?? '')
}

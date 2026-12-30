import { apiClient } from '@/services/apiClient'

export const invoiceApprovalService = {
  // One tab of student payments (`approved`), with both tabs' counts.
  list: async (params = {}) => {
    const { data } = await apiClient.get('/invoice-approvals', { params })
    return data
  },
  // The Operation Coordinator's approval of one payment; `index` is its
  // position in the student's ledger.
  approve: async (studentId, index) => {
    const { data } = await apiClient.post(`/invoice-approvals/${studentId}/${index}/approve`)
    return data
  },
}

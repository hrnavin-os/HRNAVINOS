import { apiClient } from '@/services/apiClient'

function blobDownload(response, fallback) {
  const disposition = response.headers['content-disposition'] ?? ''
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallback
  return { blob: response.data, filename }
}

// The Student and Teacher portals behind a login. Each call answers for the
// signed-in student or teacher only.
export const myPortalService = {
  student: async () => {
    const { data } = await apiClient.get('/my/student')
    return data
  },
  // `option` is 'full' or 'emi'. Opens the fee; the payment comes next.
  purchase: async ({ courseCode, programValue, option }) => {
    const { data } = await apiClient.post('/my/student/purchase', {
      course_code: courseCode,
      program_value: programValue,
      option,
    })
    return data
  },
  // The next payment and the screenshot of its confirmation. The amount is
  // worked out by the server.
  pay: async ({ mode, transactionId, file }) => {
    const form = new FormData()
    form.append('mode', mode)
    if (transactionId) form.append('transaction_id', transactionId)
    form.append('file', file)
    const { data } = await apiClient.post('/my/student/payments', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },
  invoicePdf: async (index) => {
    const response = await apiClient.get(`/my/student/payments/${index}/invoice.pdf`, { responseType: 'blob' })
    return blobDownload(response, 'invoice.pdf')
  },

  teacher: async () => {
    const { data } = await apiClient.get('/my/teacher')
    return data
  },
}

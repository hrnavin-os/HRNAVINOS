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
  // `option` is 'full', 'two_shot' or 'emi'. Opens the fee; the payment comes
  // next. A student who hasn't agreed to the Terms & Conditions yet agrees
  // here, signing with their full name.
  purchase: async ({ courseCode, programValue, option, agreeTerms = false, signedName }) => {
    const { data } = await apiClient.post('/my/student/purchase', {
      course_code: courseCode,
      program_value: programValue,
      option,
      agree_terms: agreeTerms,
      signed_name: signedName || null,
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
  // A class recording of the student's batch, from the course page. The link
  // is handed out (and counted as opened) only once the course is approved.
  openRecording: async (sessionId) => {
    const { data } = await apiClient.post(`/my/student/classes/${sessionId}/recording`)
    return data.url
  },
  // Ticks a recorded lesson of the course as done (or not). Returns the page.
  setLessonCompleted: async (lessonId, completed) => {
    const { data } = await apiClient.put(`/my/student/lessons/${lessonId}/progress`, { completed })
    return data
  },
  invoicePdf: async (index) => {
    const response = await apiClient.get(`/my/student/payments/${index}/invoice.pdf`, { responseType: 'blob' })
    return blobDownload(response, 'invoice.pdf')
  },

  // The one Certification Course and one Value-Added Program a plan with a
  // choice comes with. Once only. Returns the page.
  chooseProgramChoices: async ({ certification, valueAdded }) => {
    const { data } = await apiClient.post('/my/student/program-choices', {
      certification,
      value_added: valueAdded,
    })
    return data
  },

  // My Profile: every section the student types in. Documents go separately.
  saveProfile: async (profile) => {
    const { data } = await apiClient.put('/my/student/profile', profile)
    return data
  },
  uploadDocument: async ({ label, file }) => {
    const form = new FormData()
    form.append('label', label)
    form.append('file', file)
    const { data } = await apiClient.post('/my/student/profile/documents', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },
  uploadPhoto: async (file) => {
    const form = new FormData()
    form.append('file', file)
    const { data } = await apiClient.post('/my/student/profile/photo', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },
  removePhoto: async () => {
    const { data } = await apiClient.delete('/my/student/profile/photo')
    return data
  },
  removeDocument: async (index) => {
    const { data } = await apiClient.delete(`/my/student/profile/documents/${index}`)
    return data
  },

  teacher: async () => {
    const { data } = await apiClient.get('/my/teacher')
    return data
  },
}

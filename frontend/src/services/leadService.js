import { apiClient } from '@/services/apiClient'
import { createResourceService } from '@/services/resourceService'

export const leadService = {
  ...createResourceService('/leads'),
  // The Foundation board's Deleted History: every lead deleted from it, with
  // who deleted it, when and why. Paginated like list(), searched by name or
  // mobile.
  listDeleted: async (params = {}) => {
    const { data } = await apiClient.get('/leads/deleted', { params })
    return data
  },
  assign: async (id, assignedTo) => {
    const { data } = await apiClient.post(`/leads/${id}/assign`, { assigned_to: assignedTo })
    return data
  },
  // `filters` is the Foundation board's filter row - the same params its list
  // call takes - so the stat cards count what the table shows.
  getStats: async (section, filters = {}) => {
    const { data } = await apiClient.get('/leads/stats', {
      params: { ...(section ? { section } : {}), ...filters },
    })
    return data
  },
  // How many of the rows the table matches have joined the WhatsApp group, and
  // how many haven't - { added, not_added }. Takes the table's own params,
  // stage included, since the count sits in that table's column header.
  getWhatsAppCounts: async (params = {}) => {
    const { data } = await apiClient.get('/leads/whatsapp-counts', { params })
    return data
  },
  // Counts per distinct course, batch, payment method or payment remark, for
  // the Foundation half of the Statistics board. The Induction half is
  // inductionEntryService.getAnalytics, and the two answer in the same shape
  // so one set of panels can draw either.
  //
  // `filters` is the board's filter rail - a date window and a section -
  // applied inside the aggregation so every view on the canvas is counting the
  // same population.
  getAnalytics: async (dimension, filters = {}) => {
    const { data } = await apiClient.get('/leads/analytics', { params: { dimension, ...filters } })
    return data
  },
  // Every value already on a lead for one of the board's open dropdowns
  // (qr_code, payment_call_remarks), so one added by hand is offered on every
  // other lead too.
  getFieldOptions: async (field) => {
    const { data } = await apiClient.get(`/leads/field-options/${field}`)
    return data
  },
  getCourseOptions: async () => {
    const { data } = await apiClient.get('/leads/course-options')
    return data
  },
  // The Lead Sources (Meta-1, Retargeting...) the board's leads came from -
  // read off the Induction entries they were matched to, since a lead doesn't
  // carry one of its own. For the Foundation board's Lead Source filter.
  getLeadSourceOptions: async () => {
    const { data } = await apiClient.get('/leads/lead-source-options')
    return data
  },
  // The Sales Persons who brought the board's leads in - read off the matched
  // Induction entries too. For the Foundation board's Sales Person filter.
  getSalesPersonOptions: async () => {
    const { data } = await apiClient.get('/leads/sales-person-options')
    return data
  },
  // The batches the board's leads are in, named as the Batch column names
  // them ("Batch-30"), newest first - for the Foundation board's Batch filter.
  getBatchOptions: async () => {
    const { data } = await apiClient.get('/leads/batch-options')
    return data
  },
  // Every course a lead can be moved onto - the live programs, plus any
  // value already in the data that is no longer one. Distinct from
  // getCourseOptions, which is what is in use and is what the filter wants.
  // The Statistics Finance tab: every lead at Financial Approval or Batch
  // Confirmation, unpaginated, for the tab to total.
  getFinance: async (filters = {}) => {
    const { data } = await apiClient.get('/leads/finance', { params: filters })
    return data
  },
  getCourseCatalog: async () => {
    const { data } = await apiClient.get('/leads/course-catalog')
    return data
  },
  getTimeline: async (id) => {
    const { data } = await apiClient.get(`/leads/${id}/timeline`)
    return data
  },
  // The Induction Call Form entry this lead was matched to on mobile number,
  // or null. Fetched on demand rather than embedded in the lead, since only
  // the detail view shows it.
  getInduction: async (id) => {
    const { data } = await apiClient.get(`/leads/${id}/induction`)
    return data
  },
  // The Certification Course or Value-Added Program the lead's student
  // picked in the Student portal; reset clears it so they are asked again.
  getProgramChoices: async (id) => {
    const { data } = await apiClient.get(`/leads/${id}/program-choices`)
    return data
  },
  resetProgramChoices: async (id) => {
    const { data } = await apiClient.delete(`/leads/${id}/program-choices`)
    return data
  },
  // The Student Portal login of the student enrolled from this lead, for the
  // detail view's Credentials tab: { state, email, password_is_mobile, note }.
  getPortalLogin: async (id) => {
    const { data } = await apiClient.get(`/leads/${id}/portal-login`)
    return data
  },
  // A random password for that login: { email, password }. Shown once.
  giveTemporaryPassword: async (id) => {
    const { data } = await apiClient.post(`/leads/${id}/portal-login/temporary-password`)
    return data
  },
  getPendingReview: async () => {
    const { data } = await apiClient.get('/leads/pending-review')
    return data
  },
  review: async (id, values) => {
    const { data } = await apiClient.post(`/leads/${id}/review`, values)
    return data
  },
  // Asks the lead's section admins to chase an outstanding payment.
  // kind: 'due' | 'emi' | 'after_placement'.
  sendPaymentReminder: async (id, { kind, note }) => {
    const { data } = await apiClient.post(`/leads/${id}/payment-reminder`, { kind, note: note || null })
    return data
  },
  // Finance declaring the money isn't coming. Goes to the HR Coordinators,
  // whose removal of the student from the batch group is what marks them Lost.
  reportNonPayment: async (id, { amount, note } = {}) => {
    const { data } = await apiClient.post(`/leads/${id}/non-payment`, {
      amount: amount ?? null,
      note: note || null,
    })
    return data
  },
  assignPlan: async (id, { programInterest, paymentPlan }) => {
    const { data } = await apiClient.post(`/leads/${id}/plan`, {
      program_interest: programInterest,
      payment_plan: paymentPlan,
    })
    return data
  },
  // Money received against the lead's fee. `index` null records a new token or
  // payment (`kind`); a number corrects the one already at that index.
  recordPayment: async (
    id,
    index,
    { kind, files, removeProofUrls, remarks, receivedAmount, mode, qrCode, transactionId, upiId, balanceDueAt },
  ) => {
    const formData = new FormData()
    if (index === null) formData.append('kind', kind)
    for (const picked of files ?? []) formData.append('files', picked)
    for (const url of removeProofUrls ?? []) formData.append('remove_proof_urls', url)
    // An empty form field reads as "not sent" on the server, so clearing the
    // remark is said explicitly.
    if (remarks !== undefined) {
      if (remarks.trim()) formData.append('remarks', remarks.trim())
      else if (index !== null) formData.append('clear_remarks', 'true')
    }
    if (receivedAmount !== undefined && receivedAmount !== null && receivedAmount !== '') {
      formData.append('received_amount', receivedAmount)
    }
    if (mode) formData.append('mode', mode)
    if (qrCode?.trim()) formData.append('qr_code', qrCode.trim())
    if (transactionId?.trim()) formData.append('transaction_id', transactionId.trim())
    if (upiId?.trim()) formData.append('upi_id', upiId.trim())
    if (balanceDueAt) formData.append('balance_due_at', balanceDueAt)
    const url = index === null ? `/leads/${id}/payments` : `/leads/${id}/payments/${index}`
    const { data } = await apiClient.post(url, formData, { headers: { 'Content-Type': undefined } })
    return data
  },
  // Takes a token or payment recorded by mistake off the lead - admins only.
  // The reason goes in the DELETE body: it is typed prose, not a URL part.
  deletePayment: async (id, index, reason) => {
    const { data } = await apiClient.delete(`/leads/${id}/payments/${index}`, { data: { reason } })
    return data
  },
  // When the rest of the fee will be paid, and the remark that goes with it.
  updateBalance: async (id, { dueAt, remarks }) => {
    const { data } = await apiClient.put(`/leads/${id}/balance`, {
      due_at: dueAt || null,
      remarks: remarks?.trim() || null,
    })
    return data
  },
  // Dated remarks. Each returns the whole updated lead, so the caller can
  // drop it straight back into the leads cache instead of refetching a page
  // to learn what one row's note history now is.
  addRemark: async (id, { remarkDate, text }) => {
    const { data } = await apiClient.post(`/leads/${id}/remarks`, {
      remark_date: remarkDate || null,
      text,
    })
    return data
  },
  updateRemark: async (id, remarkId, { remarkDate, text }) => {
    const { data } = await apiClient.put(`/leads/${id}/remarks/${remarkId}`, {
      remark_date: remarkDate || null,
      text,
    })
    return data
  },
  deleteRemark: async (id, remarkId) => {
    const { data } = await apiClient.delete(`/leads/${id}/remarks/${remarkId}`)
    return data
  },
  // Finance's Approve: records the approval and moves the lead on to Batch
  // Confirmation, which puts it on the Approved Students tab. A student already
  // there has their new payment approved without being moved.
  financeApprove: async (id) => {
    const { data } = await apiClient.post(`/leads/${id}/finance-approve`)
    return data
  },
  // Turns down a new payment of a student already in Batch Confirmation, who
  // stays there. A lead still in Financial Approval is rejected by moving it
  // back instead.
  financeReject: async (id, reason) => {
    const { data } = await apiClient.post(`/leads/${id}/finance-reject`, { reason })
    return data
  },
  markLost: async (id) => {
    const { data } = await apiClient.post(`/leads/${id}/mark-lost`)
    return data
  },
  // Brings a lost student back onto the board, on the course they are
  // returning to. One call rather than a stage change plus a course edit, so
  // a lead can never end up active while still carrying the reason it was
  // written off.
  rejoin: async (id, courseInterest) => {
    const { data } = await apiClient.post(`/leads/${id}/rejoin`, { course_interest: courseInterest })
    return data
  },
}

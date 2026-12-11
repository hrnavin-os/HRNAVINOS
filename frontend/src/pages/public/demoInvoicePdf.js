// The demo page's invoice: a one-page PDF written by hand in the browser, so
// /demo-student needs no backend and no PDF library. The real invoice comes
// from the API (backend/app/services/payment_invoice_pdf.py) and looks the
// same. Uses the built-in Helvetica, so text is kept to plain ASCII.

const ascii = (value) =>
  String(value ?? '')
    .replace(/[^\x20-\x7E]/g, '?')
    .replace(/([\\()])/g, '\\$1')

const money = (amount) =>
  `Rs. ${Number(amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

const date = (value) =>
  value ? new Date(value).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '-'

export function buildDemoInvoicePdf(d) {
  // Page is A4 in points (595 x 842); y counts up from the bottom.
  const ops = []
  const text = (x, y, value, { size = 10, bold = false } = {}) =>
    ops.push(`BT /${bold ? 'F2' : 'F1'} ${size} Tf ${x} ${y} Td (${ascii(value)}) Tj ET`)
  const right = (xRight, y, value, opts = {}) =>
    // Helvetica averages ~0.5em per character: close enough to right-align.
    text(xRight - String(value).length * (opts.size ?? 10) * 0.5, y, value, opts)
  const line = (x1, y1, x2, y2) => ops.push(`${x1} ${y1} m ${x2} ${y2} l S`)

  text(40, 790, 'HRNAVINOS ERP', { size: 18, bold: true })
  right(555, 790, 'INVOICE', { size: 20, bold: true })
  text(40, 770, 'Demo invoice - sample data only', { size: 9 })

  text(40, 730, 'Billed to', { bold: true })
  text(40, 714, d.studentName)
  if (d.studentCode) text(40, 700, `Student ID: ${d.studentCode}`)

  const meta = [
    ['Invoice no.', d.invoiceNumber],
    ['Invoice date', date(new Date())],
    ['Payment date', date(d.paidAt)],
    ['Payment mode', d.mode || '-'],
    ['Transaction ID', d.transactionId || '-'],
  ]
  meta.forEach(([label, value], i) => {
    text(320, 730 - i * 16, label, { bold: true })
    right(555, 730 - i * 16, value)
  })

  // Line items
  const top = 630
  line(40, top, 555, top)
  text(46, top - 16, 'Description', { bold: true })
  right(549, top - 16, 'Amount', { bold: true })
  line(40, top - 24, 555, top - 24)
  text(46, top - 42, `${d.course} - ${d.label}`)
  right(549, top - 42, money(d.amount))
  text(46, top - 62, `GST (${d.gstRate}%)`)
  right(549, top - 62, money(d.gstAmount))
  line(40, top - 72, 555, top - 72)
  text(46, top - 90, 'Total paid', { size: 11, bold: true })
  right(549, top - 90, money(d.amount + d.gstAmount), { size: 11, bold: true })
  line(40, top - 100, 555, top - 100)

  text(40, top - 135, 'Status: PAID - verified', { bold: true })
  text(40, top - 151, `Approved by Finance: ${d.financeBy || 'Finance'}`, { size: 9 })
  text(40, top - 165, `Approved by Coordinator: ${d.coordinatorBy || 'HR Coordinator'}`, { size: 9 })
  text(40, top - 195, 'This is a computer-generated invoice and needs no signature.', { size: 9 })

  const content = ops.join('\n')
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>',
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
  ]
  let pdf = '%PDF-1.4\n'
  const offsets = objects.map((body, i) => {
    const offset = pdf.length
    pdf += `${i + 1} 0 obj\n${body}\nendobj\n`
    return offset
  })
  const xref = pdf.length
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  pdf += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`
  return new Blob([pdf], { type: 'application/pdf' })
}

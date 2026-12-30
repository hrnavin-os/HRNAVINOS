// A list of plain values as the { value, label } pairs a dropdown takes.
export const asOptions = (values) => (values ?? []).map((value) => ({ value, label: value }))

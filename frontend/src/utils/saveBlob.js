// Saves a downloaded Blob as a file, for endpoints a plain link can't reach
// (they need a bearer token, or are fetched through axios for its errors).
export function saveBlob({ blob, filename }) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}

function base64ToBlob(base64, mimeType) {
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }
  return new Blob([bytes], { type: mimeType })
}

export function createAudioUrlFromBase64(base64, mimeType) {
  const blob = base64ToBlob(base64, mimeType)
  return URL.createObjectURL(blob)
}

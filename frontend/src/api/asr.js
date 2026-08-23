import api from './client'

export async function recognizeAudio(blob, mimeType) {
  const extension = mimeType.includes('webm') ? 'webm' : 'audio'
  const formData = new FormData()
  formData.append('file', blob, `recording.${extension}`)

  const { data } = await api.post('/asr', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  })

  return data
}

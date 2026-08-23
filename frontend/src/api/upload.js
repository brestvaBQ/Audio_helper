import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8003',
})

export async function uploadAudio(blob, mimeType) {
  const extension = mimeType.includes('webm') ? 'webm' : 'audio'
  const formData = new FormData()
  formData.append('file', blob, `recording.${extension}`)

  const { data } = await api.post('/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  })

  return data
}

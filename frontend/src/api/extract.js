import api from './client'

export async function extractInfo(text) {
  const { data } = await api.post('/extract', { text })
  return data
}

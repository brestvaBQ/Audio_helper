import api from './client'

export async function finalizeReply({ midpoint, pois, category }) {
  const { data } = await api.post('/finalize', {
    midpoint,
    pois,
    category,
  })
  return data
}

import api from './client'

export async function searchPlaces({ address_a, address_b, category }) {
  const { data } = await api.post('/search', {
    address_a,
    address_b,
    category,
  })
  return data
}

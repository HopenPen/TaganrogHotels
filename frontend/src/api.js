const baseUrl = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

export async function request(path, method = 'GET', data) {
  let response
  try {
    response = await fetch(baseUrl + path, {
      method,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'TaganrogHotels' },
      body: data === undefined ? undefined : JSON.stringify(data),
    })
  } catch {
    throw new Error('Нет соединения с FastAPI. Проверьте, что backend запущен.')
  }
  if (response.status === 204) return null
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(typeof result?.detail === 'string' ? result.detail : `Ошибка сервера: ${response.status}`)
    error.status = response.status
    if (result?.errors?.length) error.message += ': ' + result.errors.map(item => item.msg).join('; ')
    throw error
  }
  return result
}

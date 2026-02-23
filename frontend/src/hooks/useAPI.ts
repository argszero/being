import axios from 'axios'

const API_BASE_URL = '/api'

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json'
  }
})

export async function sendMessageToBeing(
  universeId: string,
  beingId: string,
  content: string,
  userId: string = 'default_user'
) {
  return api.post(`/universes/${universeId}/beings/${beingId}/messages`, {
    content,
    user_id: userId
  })
}

export async function createUniverse(name: string, description: string = '') {
  return api.post('/universes', { name, description })
}

export async function listUniverses() {
  return api.get('/universes')
}

export async function createBeing(universeId: string, beingId: string, configId: string = 'assistant') {
  return api.post(`/universes/${universeId}/beings`, {
    being_id: beingId,
    config_id: configId
  })
}

export async function listBeings(universeId: string) {
  return api.get(`/universes/${universeId}/beings`)
}

export async function startTimeline(universeId: string) {
  return api.post(`/universes/${universeId}/timeline/start`)
}

export async function stopTimeline(universeId: string) {
  return api.post(`/universes/${universeId}/timeline/stop`)
}

export async function getTimelineStatus(universeId: string) {
  try {
    const response = await api.get(`/universes/${universeId}/timeline/status`)
    return response.data
  } catch (error) {
    console.error('Failed to get timeline status:', error)
    // Return a default value if timeline is not running
    return { current_beat: 0, running: false }
  }
}

export async function deleteUniverse(universeId: string) {
  return api.delete(`/universes/${universeId}`)
}

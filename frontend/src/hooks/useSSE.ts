import { useEffect, useState, useRef } from 'react'

export function useSSE(universeId: string, beingId: string, lastBeat: number = 0, enabled: boolean = true) {
  const [isConnected, setIsConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const eventSourceRef = useRef<EventSource | null>(null)
  const lastBeatRef = useRef(lastBeat)

  // Keep ref in sync with prop
  useEffect(() => {
    lastBeatRef.current = lastBeat
  }, [lastBeat])

  useEffect(() => {
    if (!universeId || !beingId || !enabled) return

    const connect = () => {
      // Use the current value from ref when connecting
      const currentLastBeat = lastBeatRef.current
      const url = `/api/sse/universes/${universeId}/beings/${beingId}/stream?last_beat=${currentLastBeat}`
      console.log('[SSE] Connecting with last_beat:', currentLastBeat)
      const eventSource = new EventSource(url)

      eventSource.onopen = () => {
        console.log('[SSE] Connected')
        setIsConnected(true)
        setError(null)
      }

      eventSource.onmessage = (event) => {
        console.log('[SSE] Received event:', event.data)
        setLastEvent(event.data)
      }

      eventSource.onerror = () => {
        console.log('[SSE] Error, will reconnect')
        setIsConnected(false)
        setError('Connection error')
        eventSource.close()

        // Reconnect after 3 seconds with current lastBeat
        setTimeout(() => {
          if (eventSourceRef.current === eventSource) {
            connect()
          }
        }, 3000)
      }

      eventSourceRef.current = eventSource
    }

    connect()

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
        eventSourceRef.current = null
      }
    }
  }, [universeId, beingId, enabled]) // Reconnect when universeId, beingId, or enabled changes

  return { isConnected, lastEvent, error }
}

import { useState, useEffect, useRef } from 'react'
import { api, sendMessageToBeing } from '../hooks/useAPI'
import { useSSE } from '../hooks/useSSE'

interface Message {
  id: string
  content: string
  sender: 'user' | 'being'
  timestamp: Date
  beat?: number
}

interface ChatProps {
  universeId: string
  beingId: string
  onDisconnect: () => void
}

function Chat({ universeId, beingId, onDisconnect }: ChatProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [beingStatus, setBeingStatus] = useState<string>('unknown')
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [timelineBeat, setTimelineBeat] = useState<number>(0)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  // Use timeline beat for SSE initial connection
  // This ensures we receive new messages from the current timeline beat
  const { isConnected: sseConnected, lastEvent } = useSSE(universeId, beingId, timelineBeat, historyLoaded)

  // Scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Fetch initial perceptions
  useEffect(() => {
    const fetchPerceptions = async () => {
      try {
        const response = await api.get(`/universes/${universeId}/beings/${beingId}/perceptions`)
        const perceptions = response.data.perceptions || []

        const initialMessages: Message[] = perceptions.map((p: any) => {
          // Extract content from nested structure if needed
          let content = p.content
          if (typeof p.content === 'object' && p.content !== null) {
            content = p.content.content || JSON.stringify(p.content)
          }
          return {
            id: `${p.beat}-${p.timestamp}`,
            content: typeof content === 'string' ? content : JSON.stringify(content),
            sender: p.source.startsWith('user:') ? 'user' : 'being',
            timestamp: new Date(p.timestamp),
            beat: p.beat
          }
        })

        setMessages(initialMessages)
        console.log('[Chat] History loaded, message count:', initialMessages.length)
      } catch (error) {
        console.error('Failed to fetch perceptions:', error)
      }
    }

    // Fetch timeline status to get current beat
    const fetchTimelineStatus = async () => {
      try {
        const response = await api.get(`/universes/${universeId}/timeline/status`)
        const currentBeat = response.data.current_beat || 0
        setTimelineBeat(currentBeat)
        console.log('[Chat] Timeline status loaded, current beat:', currentBeat)
      } catch (error) {
        console.error('Failed to fetch timeline status:', error)
        // Fallback to 0 if timeline status is not available
        setTimelineBeat(0)
      } finally {
        setHistoryLoaded(true) // Enable SSE after timeline beat is known
      }
    }

    // Fetch being status
    const fetchStatus = async () => {
      try {
        const response = await api.get(`/universes/${universeId}/beings/${beingId}`)
        setBeingStatus(response.data.status)
      } catch (error) {
        console.error('Failed to fetch status:', error)
      }
    }

    // Fetch all data in parallel
    fetchPerceptions()
    fetchTimelineStatus()
    fetchStatus()
  }, [universeId, beingId])

  // Handle SSE events
  useEffect(() => {
    if (lastEvent) {
      try {
        const event = JSON.parse(lastEvent)
        if (event.type === 'perception') {
          // Extract content from nested structure if needed
          let content = event.content
          if (typeof event.content === 'object' && event.content !== null) {
            content = event.content.content || JSON.stringify(event.content)
          }
          const newMessage: Message = {
            id: `${event.beat}-${event.timestamp}`,
            content: typeof content === 'string' ? content : JSON.stringify(content),
            sender: event.source.startsWith('user:') ? 'user' : 'being',
            timestamp: new Date(event.timestamp),
            beat: event.beat
          }
          // Avoid duplicates by checking if message already exists
          setMessages(prev => {
            const exists = prev.some(m => m.id === newMessage.id)
            if (exists) {
              return prev
            }
            return [...prev, newMessage]
          })
        }
      } catch (e) {
        // Heartbeat or other events
      }
    }
  }, [lastEvent])

  const handleSend = async () => {
    if (!input.trim() || isLoading) return

    setIsLoading(true)

    // Store input before clearing
    const messageContent = input
    setInput('')

    try {
      await sendMessageToBeing(universeId, beingId, messageContent)
      // Message will be added via SSE when it's written to perception history
    } catch (error) {
      console.error('Failed to send message:', error)
      setMessages(prev => [...prev, {
        id: `error-${Date.now()}`,
        content: 'Failed to send message. Please try again.',
        sender: 'being',
        timestamp: new Date()
      }])
    } finally {
      setIsLoading(false)
    }
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="bg-white rounded-lg shadow h-[calc(100vh-12rem)] flex flex-col">
      {/* Header */}
      <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
        <div>
          <h2 className="font-semibold text-gray-900">{beingId}</h2>
          <div className="text-xs text-gray-500">
            Universe: {universeId} | Status: {beingStatus}
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className={`w-2 h-2 rounded-full ${sseConnected ? 'bg-green-500' : 'bg-red-500'}`} />
          <button
            onClick={onDisconnect}
            className="text-sm text-gray-500 hover:text-gray-700"
          >
            Disconnect
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 ? (
          <div className="text-center text-gray-500 py-8">
            No messages yet. Start a conversation!
          </div>
        ) : (
          messages.map((message, index) => (
            <div
              key={message.id || index}
              className={`flex ${message.sender === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[70%] px-4 py-2 rounded-lg ${
                  message.sender === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'bg-gray-100 text-gray-900'
                }`}
              >
                <div className="text-sm">{message.content}</div>
                <div className={`text-xs mt-1 ${message.sender === 'user' ? 'text-blue-200' : 'text-gray-500'}`}>
                  {message.timestamp.toLocaleTimeString()}
                  {message.beat && ` • Beat ${message.beat}`}
                </div>
              </div>
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="px-4 py-3 border-t border-gray-200">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyPress}
            placeholder="Type a message..."
            className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
            rows={2}
            disabled={isLoading}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || isLoading}
            className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed"
          >
            {isLoading ? 'Sending...' : 'Send'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default Chat

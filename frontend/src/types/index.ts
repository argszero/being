export interface Being {
  id: string
  universe_id: string
  status: string
  current_beat: number
  last_processed_beat: number
  active_conversations: string[]
  current_goals: string[]
}

export interface Universe {
  id: string
  name: string
  description: string
  created_at: string
  timeline_state: {
    current_beat: number
    is_running: boolean
    being_order: string[]
  }
}

export interface Perception {
  beat: number
  timestamp: string
  type: string
  source: string
  content: string
}

export interface Message {
  message_id: string
  beat: number
  timestamp: string
  content: string
}

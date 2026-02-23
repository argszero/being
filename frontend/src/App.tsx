import { useState, useEffect } from 'react'
import Chat from './components/Chat'
import UniverseManager from './components/UniverseManager'
import BeingManager from './components/BeingManager'
import { listUniverses, createUniverse, deleteUniverse, listBeings, createBeing, startTimeline, getTimelineStatus } from './hooks/useAPI'

export type View = 'universes' | 'beings' | 'chat'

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

export interface Being {
  id: string
  status: string
  current_beat: number
  active_conversations: string[]
}

function App() {
  const [currentView, setCurrentView] = useState<View>('universes')
  const [universes, setUniverses] = useState<Universe[]>([])
  const [selectedUniverse, setSelectedUniverse] = useState<Universe | null>(null)
  const [beings, setBeings] = useState<Being[]>([])
  const [selectedBeing, setSelectedBeing] = useState<Being | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string>('')

  // Load universes on mount
  useEffect(() => {
    loadUniverses()
  }, [])

  const loadUniverses = async () => {
    try {
      setIsLoading(true)
      const response = await listUniverses()
      setUniverses(response.data)
    } catch (err) {
      setError('Failed to load universes')
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleCreateUniverse = async (name: string, description: string) => {
    try {
      setIsLoading(true)
      await createUniverse(name, description)
      await loadUniverses()
    } catch (err) {
      setError('Failed to create universe')
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleSelectUniverse = async (universe: Universe) => {
    setSelectedUniverse(universe)
    setCurrentView('beings')
    await loadBeings(universe.id)
  }

  const handleDeleteUniverse = async (universeId: string) => {
    try {
      setIsLoading(true)
      await deleteUniverse(universeId)
      await loadUniverses()
    } catch (err) {
      setError('Failed to delete universe')
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const loadBeings = async (universeId: string) => {
    try {
      setIsLoading(true)
      const response = await listBeings(universeId)
      setBeings(response.data)
    } catch (err) {
      setError('Failed to load beings')
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleCreateBeing = async (beingId: string, configId: string) => {
    if (!selectedUniverse) return
    try {
      setIsLoading(true)
      await createBeing(selectedUniverse.id, beingId, configId)
      await loadBeings(selectedUniverse.id)
    } catch (err) {
      setError('Failed to create being')
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleSelectBeing = async (being: Being) => {
    if (!selectedUniverse) return

    setSelectedBeing(being)

    // Check if timeline is running, if not start it
    try {
      const status = await getTimelineStatus(selectedUniverse.id)
      if (!status.data.running) {
        await startTimeline(selectedUniverse.id)
      }
    } catch (err) {
      console.log('Timeline may already be running or error occurred', err)
    }

    setCurrentView('chat')
  }

  const handleBack = () => {
    if (currentView === 'chat') {
      setCurrentView('beings')
      setSelectedBeing(null)
    } else if (currentView === 'beings') {
      setCurrentView('universes')
      setSelectedUniverse(null)
      setBeings([])
    }
  }

  return (
    <div className="min-h-screen bg-gray-100">
      <header className="bg-white shadow-sm">
        <div className="max-w-7xl mx-auto px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-4">
              <h1 className="text-2xl font-bold text-gray-900">Being</h1>
              {currentView !== 'universes' && (
                <button
                  onClick={handleBack}
                  className="text-sm text-blue-600 hover:text-blue-800"
                >
                  ← Back
                </button>
              )}
            </div>
            <div className="text-sm text-gray-500">
              {currentView === 'universes' && 'Select a Universe'}
              {currentView === 'beings' && selectedUniverse && `Universe: ${selectedUniverse.name}`}
              {currentView === 'chat' && selectedBeing && `Chat with ${selectedBeing.id}`}
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-6 sm:px-6 lg:px-8">
        {error && (
          <div className="mb-4 p-4 bg-red-100 text-red-700 rounded-md">
            {error}
            <button
              onClick={() => setError('')}
              className="ml-2 text-sm underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {isLoading && (
          <div className="mb-4 p-4 bg-blue-100 text-blue-700 rounded-md">
            Loading...
          </div>
        )}

        {currentView === 'universes' && (
          <UniverseManager
            universes={universes}
            onCreateUniverse={handleCreateUniverse}
            onSelectUniverse={handleSelectUniverse}
            onDeleteUniverse={handleDeleteUniverse}
          />
        )}

        {currentView === 'beings' && selectedUniverse && (
          <BeingManager
            beings={beings}
            universe={selectedUniverse}
            onCreateBeing={handleCreateBeing}
            onSelectBeing={handleSelectBeing}
          />
        )}

        {currentView === 'chat' && selectedUniverse && selectedBeing && (
          <Chat
            universeId={selectedUniverse.id}
            beingId={selectedBeing.id}
            onDisconnect={handleBack}
          />
        )}
      </main>
    </div>
  )
}

export default App

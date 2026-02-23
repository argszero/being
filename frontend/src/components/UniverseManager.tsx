import { useState } from 'react'
import type { Universe } from '../App'

interface UniverseManagerProps {
  universes: Universe[]
  onCreateUniverse: (name: string, description: string) => void
  onSelectUniverse: (universe: Universe) => void
  onDeleteUniverse: (universeId: string) => void
}

function UniverseManager({ universes, onCreateUniverse, onSelectUniverse, onDeleteUniverse }: UniverseManagerProps) {
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [newUniverseName, setNewUniverseName] = useState('')
  const [newUniverseDesc, setNewUniverseDesc] = useState('')

  const handleCreate = () => {
    if (newUniverseName.trim()) {
      onCreateUniverse(newUniverseName.trim(), newUniverseDesc.trim())
      setNewUniverseName('')
      setNewUniverseDesc('')
      setShowCreateForm(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-xl font-semibold">Universes</h2>
        <button
          onClick={() => setShowCreateForm(true)}
          className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700"
        >
          + Create Universe
        </button>
      </div>

      {showCreateForm && (
        <div className="bg-white p-6 rounded-lg shadow border">
          <h3 className="text-lg font-medium mb-4">Create New Universe</h3>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Name *
              </label>
              <input
                type="text"
                value={newUniverseName}
                onChange={(e) => setNewUniverseName(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                placeholder="My Universe"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Description
              </label>
              <input
                type="text"
                value={newUniverseDesc}
                onChange={(e) => setNewUniverseDesc(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                placeholder="Optional description"
              />
            </div>
            <div className="flex space-x-2">
              <button
                onClick={handleCreate}
                disabled={!newUniverseName.trim()}
                className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700 disabled:bg-gray-400"
              >
                Create
              </button>
              <button
                onClick={() => setShowCreateForm(false)}
                className="bg-gray-300 text-gray-700 px-4 py-2 rounded-md hover:bg-gray-400"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {universes.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          <p className="text-lg">No universes yet</p>
          <p className="text-sm mt-2">Create your first universe to get started</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {universes.map((universe) => (
            <div
              key={universe.id}
              className="bg-white p-6 rounded-lg shadow hover:shadow-md transition-shadow border relative group"
            >
              <div
                onClick={() => onSelectUniverse(universe)}
                className="cursor-pointer"
              >
                <h3 className="text-lg font-medium text-gray-900">{universe.name}</h3>
                {universe.description && (
                  <p className="text-sm text-gray-500 mt-1">{universe.description}</p>
                )}
                <div className="mt-4 text-xs text-gray-400">
                  <p>ID: {universe.id}</p>
                  <p>Created: {new Date(universe.created_at).toLocaleDateString()}</p>
                  <p>Beings: {universe.timeline_state.being_order.length}</p>
                  <p>Current Beat: {universe.timeline_state.current_beat}</p>
                </div>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  if (confirm(`Are you sure you want to delete "${universe.name}"? This will also delete all beings in this universe.`)) {
                    onDeleteUniverse(universe.id)
                  }
                }}
                className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity bg-red-100 text-red-600 hover:bg-red-200 p-2 rounded-full"
                title="Delete Universe"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default UniverseManager

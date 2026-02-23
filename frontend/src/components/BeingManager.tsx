import { useState } from 'react'
import type { Being, Universe } from '../App'

interface BeingManagerProps {
  beings: Being[]
  universe: Universe
  onCreateBeing: (beingId: string, configId: string) => void
  onSelectBeing: (being: Being) => void
}

function BeingManager({ beings, universe, onCreateBeing, onSelectBeing }: BeingManagerProps) {
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [newBeingId, setNewBeingId] = useState('')
  const [configId, setConfigId] = useState('assistant')

  const handleCreate = () => {
    if (newBeingId.trim()) {
      onCreateBeing(newBeingId.trim(), configId)
      setNewBeingId('')
      setShowCreateForm(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-semibold">Beings</h2>
          <p className="text-sm text-gray-500">
            Universe: {universe.name} ({universe.id})
          </p>
        </div>
        <button
          onClick={() => setShowCreateForm(true)}
          className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700"
        >
          + Create Being
        </button>
      </div>

      {showCreateForm && (
        <div className="bg-white p-6 rounded-lg shadow border">
          <h3 className="text-lg font-medium mb-4">Create New Being</h3>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Being ID *
              </label>
              <input
                type="text"
                value={newBeingId}
                onChange={(e) => setNewBeingId(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                placeholder="my-assistant"
              />
              <p className="text-xs text-gray-500 mt-1">
                Unique identifier for this Being (e.g., assistant, helper, friend)
              </p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Configuration
              </label>
              <select
                value={configId}
                onChange={(e) => setConfigId(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="assistant">Assistant (Default)</option>
              </select>
              <p className="text-xs text-gray-500 mt-1">
                Configuration template determines personality and capabilities
              </p>
            </div>
            <div className="flex space-x-2">
              <button
                onClick={handleCreate}
                disabled={!newBeingId.trim()}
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

      {beings.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          <p className="text-lg">No beings in this universe yet</p>
          <p className="text-sm mt-2">Create your first Being to start chatting</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {beings.map((being) => (
            <div
              key={being.id}
              onClick={() => onSelectBeing(being)}
              className="bg-white p-6 rounded-lg shadow hover:shadow-md cursor-pointer transition-shadow border"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-medium text-gray-900">{being.id}</h3>
                <span className={`px-2 py-1 text-xs rounded-full ${
                  being.status === 'ACTIVE' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'
                }`}>
                  {being.status}
                </span>
              </div>
              <div className="mt-4 text-sm text-gray-500 space-y-1">
                <p>Current Beat: {being.current_beat}</p>
                <p>Active Conversations: {being.active_conversations.length}</p>
              </div>
              <div className="mt-4 pt-4 border-t">
                <span className="text-blue-600 text-sm">Click to chat →</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default BeingManager

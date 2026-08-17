export type SystemStatus = 'online' | 'degraded' | 'planned'

export interface ConnectedSystem {
  id: string
  name: string
  short: string
  status: SystemStatus
  description: string
  capabilities: string[]
  accent: string
  icon: string
}

export const systems: ConnectedSystem[] = [
  {
    id: 'ticketing',
    name: 'Hospital Ticketing',
    short: 'Ticketing',
    status: 'online',
    description: 'Create, track, and resolve ICT & operational support tickets.',
    capabilities: [
      'Get my tickets',
      'Search tickets',
      'Create ticket',
      'Assign ticket',
      'Ticket statistics',
      'Add comment',
    ],
    accent: '#0f766e',
    icon: 'confirmation_number',
  },
  {
    id: 'hms',
    name: 'Hospital Management',
    short: 'HMS',
    status: 'planned',
    description: 'Staff, patients, wards, claims, and hospital operations.',
    capabilities: [
      'Staff and user roster',
      'Main HMS claims',
      'Imported GHIMS XML batches',
      'Search patients',
    ],
    accent: '#0369a1',
    icon: 'apartment',
  },
  {
    id: 'knowledge',
    name: 'Knowledge',
    short: 'Knowledge',
    status: 'planned',
    description: 'Approved SOPs, policies, and institutional documents.',
    capabilities: ['Search SOPs', 'Search policies', 'Get document version'],
    accent: '#b45309',
    icon: 'menu_book',
  },
]

export const capabilityPills = [
  { id: 'tickets', label: 'My tickets', prompt: 'How many open tickets do I have?' },
  { id: 'hms-users', label: 'HMS users', prompt: 'How many users are on the HMS?' },
  { id: 'hms-imported', label: 'Imported claims', prompt: 'How many imported GHIMS claims are in June?' },
  { id: 'stats', label: 'Ticket stats', prompt: 'Give me open, pending, and closed ticket counts.' },
  { id: 'systems', label: 'System health', prompt: 'What connected systems are online right now?' },
]

export const historyGroups = [
  {
    label: 'Today',
    items: ['Open ticket counts', 'Pharmacy printer issue'],
  },
  {
    label: 'Yesterday',
    items: ['Assign ticket to tech1'],
  },
  {
    label: 'Previous 7 days',
    items: ['Ward A network outage', 'Escalation summary'],
  },
]

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  meta?: string
  actions?: string[]
  pendingActionId?: string
  pendingKind?: string
  pendingLabel?: string
  requiresConfirmation?: boolean
  working?: boolean
}

export const demoThread: ChatMessage[] = [
  {
    id: '1',
    role: 'user',
    content: 'How many tickets do I have open?',
  },
  {
    id: '2',
    role: 'assistant',
    content:
      'You currently have 7 open tickets.\n\nCritical: 1\nHigh: 2\nNormal: 3\nLow: 1',
    meta: 'Source · Hospital Ticketing · scope: your tickets',
    actions: ['Show the tickets', 'Break down by status', 'Create a ticket'],
  },
]

import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ReleaseNotesGate from '../components/releaseNotes/ReleaseNotesGate'
import { AuthProvider } from '../context/AuthContext'
import type { ReleaseNote } from '../components/releaseNotes/releaseNotes'

const notes: ReleaseNote[] = [
    { id: '2026-12-14', date: '2026-12-14', items: { sk: ['Novinka B'], en: ['News B'] } },
    { id: '2026-12-07', date: '2026-12-07', items: { sk: ['Novinka A'], en: ['News A'] } },
]

function renderGate(authenticated = true) {
    if (authenticated) {
        localStorage.setItem('token', 'fake-jwt-token')
        localStorage.setItem('user', JSON.stringify({ id: 'u-1', email: null, userId: 1, roles: ['Player'] }))
    }
    return render(
        <AuthProvider>
            <ReleaseNotesGate notes={notes} />
        </AuthProvider>,
    )
}

describe('ReleaseNotesGate', () => {
    beforeEach(() => localStorage.clear())

    test('does not show anything to a signed-out visitor', () => {
        renderGate(false)
        expect(screen.queryByRole('dialog')).toBeNull()
    })

    test('first time after sign-in shows only the latest notes', () => {
        renderGate()
        expect(screen.getByRole('dialog')).toBeDefined()
        expect(screen.getByText(/Novinka B|News B/)).toBeDefined()
        expect(screen.queryByText(/Novinka A|News A/)).toBeNull()
    })

    test('closing marks the notes as seen for this user', async () => {
        renderGate()
        await userEvent.click(screen.getByRole('button', { name: /rozumiem|got it/i }))
        expect(screen.queryByRole('dialog')).toBeNull()
        expect(localStorage.getItem('releaseNotesSeen:u-1')).toBe('2026-12-14')
    })

    test('shows nothing when the latest notes were already seen', () => {
        localStorage.setItem('releaseNotesSeen:u-1', '2026-12-14')
        renderGate()
        expect(screen.queryByRole('dialog')).toBeNull()
    })

    test('shows all notes newer than the last seen ones', () => {
        localStorage.setItem('releaseNotesSeen:u-1', '2026-11-30')
        renderGate()
        expect(screen.getByText(/Novinka B|News B/)).toBeDefined()
        expect(screen.getByText(/Novinka A|News A/)).toBeDefined()
    })
})

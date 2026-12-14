import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { rest } from 'msw'
import { server } from '../mocks/server'
import ReleaseNotesGate from '../components/releaseNotes/ReleaseNotesGate'
import { AuthProvider } from '../context/AuthContext'
import type { ReleaseNote } from '../components/releaseNotes/releaseNotes'

const notes: ReleaseNote[] = [
    { id: '2026-12-14', date: '2026-12-14', items: { sk: ['Novinka B'], en: ['News B'] } },
    { id: '2026-12-07', date: '2026-12-07', items: { sk: ['Novinka A'], en: ['News A'] } },
]

function played(last: string | null, previous: string | null = null) {
    server.use(
        rest.get('*/api/stats/last-played-date', (_req, res, ctx) =>
            res(ctx.json({ lastPlayedDate: last, previousPlayedDate: previous })),
        ),
    )
}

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

const newsB = /Novinka B|News B/
const newsA = /Novinka A|News A/

describe('ReleaseNotesGate', () => {
    beforeEach(() => localStorage.clear())

    test('does not show anything to a signed-out visitor', async () => {
        played('2026-12-18', '2026-12-11')
        renderGate(false)
        await new Promise((r) => setTimeout(r, 50))
        expect(screen.queryByRole('dialog')).toBeNull()
    })

    test('shows only notes from the last played week', async () => {
        played('2026-12-18', '2026-12-11')
        renderGate()
        expect(await screen.findByText(newsB)).toBeDefined()
        expect(screen.queryByText(newsA)).toBeNull()
    })

    test('notes newer than the last game night wait for the next one', async () => {
        played('2026-12-11', '2026-12-04')
        renderGate()
        expect(await screen.findByText(newsA)).toBeDefined()
        expect(screen.queryByText(newsB)).toBeNull()
    })

    test('a note dated on the game night belongs to that week', async () => {
        played('2026-12-14', '2026-12-07')
        renderGate()
        expect(await screen.findByText(newsB)).toBeDefined()
        expect(screen.queryByText(newsA)).toBeNull()
    })

    test('with only one game night ever played, shows all notes up to it', async () => {
        played('2026-12-18')
        renderGate()
        await waitFor(() => expect(screen.getByText(newsB)).toBeDefined())
        expect(screen.getByText(newsA)).toBeDefined()
    })

    test('unseen notes from older weeks are not shown any more', async () => {
        played('2026-12-25', '2026-12-18')
        renderGate()
        await new Promise((r) => setTimeout(r, 50))
        expect(screen.queryByRole('dialog')).toBeNull()
    })

    test('shows nothing when nothing was ever played', async () => {
        played(null)
        renderGate()
        await new Promise((r) => setTimeout(r, 50))
        expect(screen.queryByRole('dialog')).toBeNull()
    })

    test('closing marks the shown notes as seen for this user', async () => {
        played('2026-12-18', '2026-12-11')
        renderGate()
        await userEvent.click(await screen.findByRole('button', { name: /rozumiem|got it/i }))
        expect(screen.queryByRole('dialog')).toBeNull()
        expect(localStorage.getItem('releaseNotesSeen:u-1')).toBe('2026-12-14')
    })

    test('shows nothing when the week\'s notes were already seen', async () => {
        localStorage.setItem('releaseNotesSeen:u-1', '2026-12-14')
        played('2026-12-18', '2026-12-11')
        renderGate()
        await new Promise((r) => setTimeout(r, 50))
        expect(screen.queryByRole('dialog')).toBeNull()
    })
})

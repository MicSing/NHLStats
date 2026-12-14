import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../context/AuthContext'
import Modal from '../Modal'
import apiClient from '../../services/apiClient'
import { releaseNotes as defaultNotes, type ReleaseNote } from './releaseNotes'

const storageKey = (userId: string) => `releaseNotesSeen:${userId}`

interface PlayedDates {
    lastPlayedDate: string | null
    previousPlayedDate: string | null
}

/**
 * Notes to show: only those from the last played week, i.e. dated after the previous game
 * night and on or before the last one, and not seen yet. Notes dated after the last game night
 * wait for the next one; notes from older weeks are not shown any more.
 */
function unseenNotes(notes: ReleaseNote[], played: PlayedDates, lastSeen: string | null): ReleaseNote[] {
    const { lastPlayedDate: last, previousPlayedDate: previous } = played
    if (!last) return []
    return notes
        .filter((n) => n.date <= last && (!previous || n.date > previous))
        .filter((n) => lastSeen === null || n.id > lastSeen)
        .sort((a, b) => b.id.localeCompare(a.id))
}

/** Shows "What's new" once to a signed-in user after each played game night: the news of that week. */
export default function ReleaseNotesGate({ notes = defaultNotes }: { notes?: ReleaseNote[] }) {
    const { user, isAuthenticated } = useAuth()
    const { t, i18n } = useTranslation()
    const [dismissedFor, setDismissedFor] = useState<string | null>(null)
    const [played, setPlayed] = useState<PlayedDates | null>(null)

    useEffect(() => {
        if (!isAuthenticated) return
        let cancelled = false
        apiClient
            .get<PlayedDates>('/api/stats/last-played-date')
            .then((r) => { if (!cancelled) setPlayed(r) })
            .catch(() => { /* no notes when the date is unknown */ })
        return () => { cancelled = true }
    }, [isAuthenticated])

    if (!isAuthenticated || !user?.id || !played || dismissedFor === user.id) return null

    const pending = unseenNotes(notes, played, localStorage.getItem(storageKey(user.id)))
    if (pending.length === 0) return null

    const lang = i18n.language?.startsWith('sk') ? 'sk' : 'en'
    const close = () => {
        localStorage.setItem(storageKey(user.id), pending[0].id)
        setDismissedFor(user.id)
    }

    return (
        <Modal title={t('releaseNotes.title')} onClose={close} closeOnBackdropClick>
            <div className="space-y-5">
                {pending.map((note) => (
                    <section key={note.id}>
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted mb-2">
                            {new Date(note.date).toLocaleDateString(lang === 'sk' ? 'sk-SK' : 'en-GB')}
                        </h3>
                        <ul className="list-disc pl-5 space-y-2 text-sm text-text">
                            {note.items[lang].map((item) => (
                                <li key={item}>{item}</li>
                            ))}
                        </ul>
                    </section>
                ))}
                <div className="flex justify-end">
                    <button onClick={close} className="btn-primary">
                        {t('releaseNotes.gotIt')}
                    </button>
                </div>
            </div>
        </Modal>
    )
}

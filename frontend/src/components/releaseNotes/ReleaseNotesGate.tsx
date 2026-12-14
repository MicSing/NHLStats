import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../context/AuthContext'
import Modal from '../Modal'
import { releaseNotes as defaultNotes, type ReleaseNote } from './releaseNotes'

const storageKey = (userId: string) => `releaseNotesSeen:${userId}`

/** Notes the user hasn't seen yet; a user who has never closed any sees only the latest entry. */
function unseenNotes(notes: ReleaseNote[], lastSeen: string | null): ReleaseNote[] {
    const sorted = [...notes].sort((a, b) => b.id.localeCompare(a.id))
    if (lastSeen === null) return sorted.slice(0, 1)
    return sorted.filter((n) => n.id > lastSeen)
}

/** Shows "What's new" once to a signed-in user after a new release note is added. */
export default function ReleaseNotesGate({ notes = defaultNotes }: { notes?: ReleaseNote[] }) {
    const { user, isAuthenticated } = useAuth()
    const { t, i18n } = useTranslation()
    const [dismissedFor, setDismissedFor] = useState<string | null>(null)

    if (!isAuthenticated || !user?.id || dismissedFor === user.id) return null

    const pending = unseenNotes(notes, localStorage.getItem(storageKey(user.id)))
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

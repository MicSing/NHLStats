import type { DraftLeg } from './bettingTypes'

export interface StoredDraft {
    legs: DraftLeg[]
    stakeInput: string
}

const EMPTY: StoredDraft = { legs: [], stakeInput: '0' }

export function draftStorageKey(userId: number): string {
    return `betting.draft.${userId}`
}

function isDraftLeg(v: unknown): v is DraftLeg {
    if (!v || typeof v !== 'object') return false
    const l = v as Record<string, unknown>
    return (
        typeof l.key === 'string' &&
        typeof l.matchId === 'number' &&
        typeof l.betType === 'string' &&
        typeof l.odds === 'number' &&
        typeof l.occasions === 'number'
    )
}

/** Reads the user's unsent ticket draft, so it survives page reloads and tab switches. */
export function loadDraft(userId: number): StoredDraft {
    try {
        const raw = localStorage.getItem(draftStorageKey(userId))
        if (!raw) return EMPTY
        const parsed = JSON.parse(raw) as Partial<StoredDraft>
        const legs = Array.isArray(parsed.legs) ? parsed.legs.filter(isDraftLeg) : []
        const stakeInput = typeof parsed.stakeInput === 'string' ? parsed.stakeInput : '0'
        return { legs, stakeInput }
    } catch {
        return EMPTY
    }
}

export function saveDraft(userId: number, draft: StoredDraft): void {
    try {
        if (draft.legs.length === 0 && (draft.stakeInput === '0' || draft.stakeInput === '')) {
            localStorage.removeItem(draftStorageKey(userId))
        } else {
            localStorage.setItem(draftStorageKey(userId), JSON.stringify(draft))
        }
    } catch {
        /* storage unavailable or full — the draft just won't persist */
    }
}

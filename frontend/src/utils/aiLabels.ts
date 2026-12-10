import type { MatchEventAssist } from '../types/match'

/** A player no user played (a computer-controlled teammate) is shown as "Name (AI)". */
export function withAi(name: string | null | undefined, isAi: boolean | undefined): string {
    const n = (name ?? '').trim()
    return isAi && n ? `${n} (AI)` : n
}

/** "Mackenzie Blackwood (AI), Cale Makar" — empty when the goal has no assists. */
export function assistNames(assists: MatchEventAssist[] | null | undefined): string {
    return (assists ?? [])
        .map((a) => withAi(a.playerName, a.isAi))
        .filter(Boolean)
        .join(', ')
}

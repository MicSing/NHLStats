import { render, screen } from '@testing-library/react'
import type { Match, MatchEvent } from '../types/match'
import { CompletionType, MatchPhase } from '../types/match'
import { ToastProvider } from '../context/ToastContext'
import MatchEventTimeline from '../components/MatchEventTimeline'
import PlayoffEventTimeline from '../components/season/PlayoffEventTimeline'

const base: MatchEvent = {
    id: 1,
    matchId: 1,
    orderIndex: 1,
    eventType: 'Goal',
    isOpponent: false,
    eventSubtype: null,
    userMatchGoalId: null,
    userMatchPenaltyId: null,
    userMatchPointId: null,
    rosterPlayerId: null,
    playerName: null,
    userMatchId: null,
    userName: null,
    pointReasonName: null,
    pointType: null,
    goalType: 'Regular',
    createdAt: '2026-12-01T00:00:00Z',
}

const userGoalWithAiAssist: MatchEvent = {
    ...base,
    userMatchGoalId: 5,
    rosterPlayerId: 7,
    playerName: 'Nathan MacKinnon',
    userName: 'Tommy',
    isAi: false,
    assists: [
        { rosterPlayerId: 8, playerName: 'Mackenzie Blackwood', userId: null, userName: null, isAi: true },
        { rosterPlayerId: 9, playerName: 'Cale Makar', userId: 3, userName: 'Janko', isAi: false },
    ],
}

const aiGoal: MatchEvent = {
    ...base,
    id: 2,
    orderIndex: 2,
    rosterPlayerId: 8,
    playerName: 'Mikko Rantanen',
    isAi: true,
    assists: [],
}

const match: Match = {
    id: 1,
    seasonId: 1,
    matchNumber: 1,
    homeTeamId: 10,
    homeTeamName: 'Colorado Avalanche',
    homeTeamShortName: 'COL',
    awayTeamId: 20,
    awayTeamName: 'Dallas Stars',
    awayTeamShortName: 'DAL',
    homeScore: 2,
    awayScore: 0,
    matchDate: '2026-12-01T00:00:00Z',
    completionType: CompletionType.RegularTime,
    phase: MatchPhase.Playoff,
    playoffRound: 1,
}

describe('AI goals and assists', () => {
    test('match timeline labels AI scorers and AI assists', () => {
        render(
            <ToastProvider>
                <MatchEventTimeline
                    matchId={1}
                    events={[userGoalWithAiAssist, aiGoal]}
                    isAuth={false}
                    homeTeamName="COL"
                    awayTeamName="DAL"
                    isHomeHosted
                    onEventsChanged={async () => {}}
                />
            </ToastProvider>,
        )
        expect(screen.getByText('Nathan MacKinnon')).toBeInTheDocument()
        expect(screen.getByText(/Mackenzie Blackwood \(AI\), Cale Makar/)).toBeInTheDocument()
        expect(screen.getByText('Mikko Rantanen (AI)')).toBeInTheDocument()
    })

    test('playoff timeline (Časová os) labels AI scorers and AI assists', () => {
        render(<PlayoffEventTimeline events={[userGoalWithAiAssist, aiGoal]} match={match} hostedTeamId={10} />)
        expect(screen.getByText(/Mackenzie Blackwood \(AI\), Cale Makar/)).toBeInTheDocument()
        expect(screen.getByText('Mikko Rantanen (AI)')).toBeInTheDocument()
    })
})

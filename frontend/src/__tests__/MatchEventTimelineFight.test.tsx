import { render, screen } from '@testing-library/react'
import type { Match, MatchEvent } from '../types/match'
import { CompletionType, MatchPhase } from '../types/match'
import { ToastProvider } from '../context/ToastContext'
import MatchEventTimeline from '../components/MatchEventTimeline'
import PlayoffEventTimeline from '../components/season/PlayoffEventTimeline'

const fight = (id: number, outcome: 'Won' | 'Lost', playerName: string, userName: string): MatchEvent => ({
    id,
    matchId: 1,
    orderIndex: id,
    eventType: 'Fight',
    isOpponent: false,
    eventSubtype: outcome,
    userMatchGoalId: null,
    userMatchPenaltyId: null,
    userMatchPointId: null,
    rosterPlayerId: id,
    playerName,
    userMatchId: id,
    userName,
    pointReasonName: null,
    pointType: null,
    goalType: null,
    createdAt: '2026-12-01T00:00:00Z',
    userMatchFightId: id,
    fightOutcome: outcome,
})

const events = [fight(1, 'Won', 'Tom Wilson', 'Tommy'), fight(2, 'Lost', 'Ryan Reaves', 'Janko')]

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
    homeScore: 0,
    awayScore: 0,
    matchDate: '2026-12-01T00:00:00Z',
    completionType: CompletionType.RegularTime,
    phase: MatchPhase.Playoff,
    playoffRound: 1,
}

describe('fight events', () => {
    test('match timeline shows each fight with its outcome, player and user', () => {
        render(
            <ToastProvider>
                <MatchEventTimeline
                    matchId={1}
                    events={events}
                    isAuth={false}
                    homeTeamName="COL"
                    awayTeamName="DAL"
                    isHomeHosted
                    onEventsChanged={async () => {}}
                />
            </ToastProvider>,
        )
        expect(screen.getByText('Fight won - Tom Wilson')).toBeInTheDocument()
        expect(screen.getByText('Tommy')).toBeInTheDocument()
        expect(screen.getByText('Fight lost - Ryan Reaves')).toBeInTheDocument()
        expect(screen.getByText('Janko')).toBeInTheDocument()
    })

    test('playoff timeline shows each fight with its outcome and player', () => {
        render(<PlayoffEventTimeline events={events} match={match} hostedTeamId={10} />)
        expect(screen.getByText('Fight won - Tom Wilson')).toBeInTheDocument()
        expect(screen.getByText('Fight lost - Ryan Reaves')).toBeInTheDocument()
    })
})
